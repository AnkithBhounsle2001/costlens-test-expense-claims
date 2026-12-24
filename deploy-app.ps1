# Builds the app image in Azure and deploys the Kubernetes objects, after `terraform apply`.
# Run it from this folder, signed in with `az login`, in the same terminal where you ran Terraform. Needs kubectl
# (`az aks install-cli`). Secrets go from Terraform's outputs straight into Kubernetes; none is written to a file.
$ErrorActionPreference = "Stop"

function Get-Output($name) { terraform output -raw $name }

$group = Get-Output resource_group
$cluster = Get-Output cluster_name
$registry = Get-Output registry_name
$server = Get-Output registry_login_server
$tag = git rev-parse --short HEAD
$build = Join-Path $PSScriptRoot "build"
New-Item -ItemType Directory -Force (Join-Path $build "overlay") | Out-Null

# 1. Build the image in Azure, for the cluster's Arm nodes. No Docker needed here.
az acr build --registry $registry --platform linux/arm64 --image "claims:$tag" (Join-Path $PSScriptRoot "src")
if ($LASTEXITCODE -ne 0) { throw "The image build failed." }

# 2. A kubeconfig for this cluster only, kept in build\ (git ignores it).
$env:KUBECONFIG = Join-Path $build "kubeconfig"
az aks get-credentials --resource-group $group --name $cluster --file $env:KUBECONFIG --overwrite-existing
if ($LASTEXITCODE -ne 0) { throw "Could not get the cluster's credentials." }

# 3. Namespace and Secrets.
kubectl apply -f (Join-Path $PSScriptRoot "k8s\namespace.yaml")
kubectl -n claims create secret generic claims-db --from-literal="password=$(Get-Output database_password)" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n claims create secret generic claims-storage --from-literal="connection-string=$(Get-Output storage_connection_string)" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n claims create secret docker-registry acr-pull --docker-server=$server --docker-username="$(Get-Output registry_username)" --docker-password="$(Get-Output registry_password)" --dry-run=client -o yaml | kubectl apply -f -

# 4. Everything else, with this build's image.
@"
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../../k8s
images:
  - name: claims
    newName: $server/claims
    newTag: "$tag"
"@ | Out-File -Encoding ascii (Join-Path $build "overlay\kustomization.yaml")
kubectl apply -k (Join-Path $build "overlay")
if ($LASTEXITCODE -ne 0) { throw "Applying the Kubernetes objects failed." }

kubectl -n claims rollout status statefulset/claims-db --timeout=5m
kubectl -n claims rollout status deployment/claims-api --timeout=5m
kubectl -n claims get pods -o wide
