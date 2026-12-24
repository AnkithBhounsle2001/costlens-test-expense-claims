# Builds the app image in Azure and deploys the Kubernetes objects, after `terraform apply`.
# Run it from this folder, signed in with `az login`, in the same terminal where you ran Terraform. Needs kubectl
# (`az aks install-cli`). Secrets go from Terraform's outputs straight into Kubernetes; none is written to a file.
# Failures are caught by exit code: in Windows PowerShell, "Stop" would also stop on the warnings az writes to stderr
# when the output is redirected.
$ErrorActionPreference = "Continue"

function Get-Output($name) {
  $value = terraform output -raw $name
  if ($LASTEXITCODE -ne 0) { throw "Could not read the Terraform output $name." }
  $value
}
function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed." } }

$group = Get-Output resource_group
$cluster = Get-Output cluster_name
$registry = Get-Output registry_name
$server = Get-Output registry_login_server
$tag = git rev-parse --short HEAD
$build = Join-Path $PSScriptRoot "build"
New-Item -ItemType Directory -Force (Join-Path $build "overlay") | Out-Null

# 1. Build the image in Azure, for the cluster's Arm nodes, unless this commit's image is already there. No Docker needed
# here. The build is queued and then checked every 15 seconds: on Windows, az can fail while streaming the build log or
# hang waiting for it. If the build fails, read its log with `az acr task logs --registry <name> --run-id <id>`.
$tags = az acr repository show-tags --name $registry --repository claims -o tsv 2>$null
if ($tags -notcontains $tag) {
  az acr build --registry $registry --platform linux/arm64 --image "claims:$tag" --no-wait (Join-Path $PSScriptRoot "src")
  Assert-Ok "Queuing the image build"
  # With --no-wait, az doesn't print the run ID, so take the registry's newest run. (Filtering by image fails until the
  # build has pushed it.)
  $runId = az acr task list-runs --registry $registry --top 1 --query "[0].runId" -o tsv
  if (-not $runId) { throw "Could not find the image build that was just queued." }
  do {
    Start-Sleep -Seconds 15
    $status = az acr task show-run --registry $registry --run-id $runId --query status -o tsv
  } while ($status -in @("Queued", "Started", "Running"))
  if ($status -ne "Succeeded") { throw "The image build $runId ended as $status." }
}

# 2. A kubeconfig for this cluster only, kept in build\ (git ignores it).
$env:KUBECONFIG = Join-Path $build "kubeconfig"
az aks get-credentials --resource-group $group --name $cluster --file $env:KUBECONFIG --overwrite-existing
if ($LASTEXITCODE -ne 0) { throw "Could not get the cluster's credentials." }

# 3. Namespace and Secrets.
kubectl apply -f (Join-Path $PSScriptRoot "k8s\namespace.yaml")
Assert-Ok "Creating the namespace"
kubectl -n claims create secret generic claims-db --from-literal="password=$(Get-Output database_password)" --dry-run=client -o yaml | kubectl apply -f -
Assert-Ok "Creating the database secret"
kubectl -n claims create secret generic claims-storage --from-literal="connection-string=$(Get-Output storage_connection_string)" --dry-run=client -o yaml | kubectl apply -f -
Assert-Ok "Creating the storage secret"
kubectl -n claims create secret docker-registry acr-pull --docker-server=$server --docker-username="$(Get-Output registry_username)" --docker-password="$(Get-Output registry_password)" --dry-run=client -o yaml | kubectl apply -f -
Assert-Ok "Creating the registry secret"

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
Assert-Ok "Starting the database"
kubectl -n claims rollout status deployment/claims-api --timeout=5m
Assert-Ok "Starting the API"
kubectl -n claims get pods -o wide
