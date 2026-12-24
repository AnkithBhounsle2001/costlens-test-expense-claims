# Expense Claims on Azure Kubernetes Service

A small event-driven app on AKS. Staff submit expense claims with a receipt. A worker that scales with a queue checks
each receipt against the claim and the expense policy, and a nightly job writes a report.

![Architecture](architecture-aks.png)

| Part | Kubernetes / Azure | File |
|---|---|---|
| Cluster: Free tier, one node pool over zones 1 and 2, KEDA, application routing (internal NGINX), Container Insights | Azure Kubernetes Service | `aks.tf` |
| App image, built in Azure for Arm | Azure Container Registry, Basic | `aks.tf`, `src/Dockerfile` |
| Receipts, reports and the receipt job queue | Azure Storage: blobs and a queue | `main.tf` |
| Pod logs, and CPU and memory use per container | Log Analytics with a Container Insights data collection rule | `monitoring.tf` |
| Claims API | Deployment, Service, Ingress | `k8s/api.yaml`, `k8s/ingress.yaml`, `src/api.py` |
| Receipt worker, 0 to 3 copies by queue length | Deployment and KEDA ScaledObject | `k8s/worker.yaml`, `src/worker.py` |
| Claims database | PostgreSQL StatefulSet on an 8 GiB Azure disk | `k8s/database.yaml`, `src/store.py` |
| Load generator, weekdays 9 am to 7 pm IST | CronJob | `k8s/loadgen.yaml`, `src/loadgen.py` |
| Monthly report, nightly | CronJob | `k8s/report.yaml`, `src/report.py` |
| Receipt backfill, one-off | Job | `k8s/backfill.yaml`, `src/backfill.py` |
| Monthly cost alert | Cost Management budget | `budget.tf` |

## API

Reached through the ingress, only inside the cluster (`http://nginx.app-routing-system.svc.cluster.local`). Money is
whole paise.

| Request | Does |
|---|---|
| `POST /claims` | Takes `employee`, `team`, `category` (`meals`, `travel`, `lodging`, `other`), `amount_paise` and `receipt` text. Answers `202` with the pending claim and queues the receipt check. |
| `GET /claims/{id}` | Reads one claim, with its status (`pending`, `approved` or `flagged`) and the reason |
| `GET /claims?status=flagged` | Lists up to 50 claims with that status, newest first; `pending` if left out |

The worker approves a claim when the receipt's `TOTAL INR` line matches the claimed amount and the amount is within the
category's limit: meals ₹2,000, travel ₹25,000, lodging ₹8,000, other ₹5,000. Otherwise it flags the claim and says why.

## Security

- Nothing is reachable from the internet. The ingress controller has only an internal load balancer, and every
  Service is `ClusterIP`.
- Containers run as non-root, without privilege escalation and with all capabilities dropped. App containers have
  read-only file systems.
- Secrets (the database password, the storage connection string and the registry pull credential) go from Terraform's
  outputs straight into Kubernetes Secrets through `deploy-app.ps1`. None is written to a file or committed.
- With **Contributor** access only, the cluster can't be given roles. So the pods use a storage connection string, not
  a managed identity, and images are pulled with the registry's admin credential. With Role Based Access Control
  Administrator, both can move to workload identity and `AcrPull`.
- The cluster uses local Kubernetes accounts. `deploy-app.ps1` keeps its kubeconfig in `build\`, which git ignores.

## Tags

Every Azure resource that supports tags gets these, set once in `variables.tf`: `env`, `owner`, `product`,
`cost-center`, `backup`, `managed-by`, `auto-stop`, `expiration-date`.

## Access you need

- **Contributor** on the subscription, or on one resource group (then set `create_resource_group = false`).
- These resource providers registered in the subscription: `Microsoft.ContainerService`, `Microsoft.ContainerRegistry`,
  `Microsoft.Storage`, `Microsoft.Insights`, `Microsoft.OperationalInsights`, `Microsoft.Consumption`.
- Quota for 4 vCPUs of the node size's family in the region, and the size allowed in zones 1 and 2:
  `az vm list-usage -l centralindia -o table` and `az vm list-skus -l centralindia --size Standard_D2pls_v6 --all -o table`.
- `kubectl`: `az aks install-cli`.

## Deploy

You need Terraform 1.10 or later and the Azure CLI. Run these in PowerShell from this folder.

1. Sign in and pick the subscription: `az login`, then `az account set --subscription "<subscription ID>"`.
2. Terraform state goes in the shared `finops-costlens-tfstate` storage account. If it doesn't exist yet, create it as
   described in the Bookings API README (`azure` branch of `costlens-test-bookings-serverless`).
3. Copy `terraform.tfvars.example` to `terraform.tfvars` and `backend.hcl.example` to `backend.hcl`, and fill them in.
   Git ignores both copies.
4. Create the Azure resources (about 10 minutes):

   ```powershell
   $env:TF_DATA_DIR = "$env:LOCALAPPDATA\terraform-data\expense-claims-azure"   # keeps downloads out of synced folders
   terraform init "-backend-config=backend.hcl"
   terraform plan "-out=claims.tfplan"
   terraform apply claims.tfplan
   ```

5. Build the image and deploy the app: `.\deploy-app.ps1`.
6. Watch it: `$env:KUBECONFIG = "build\kubeconfig"; kubectl -n claims get pods,scaledobject,cronjob`.

## Stop or remove

- Stop the test traffic: `kubectl -n claims patch cronjob loadgen -p '{"spec":{"suspend":true}}'`. The nodes keep
  running and costing money.
- Remove everything except the state storage: `terraform destroy`. This deletes the claims and receipts.

## Test

None of these need an Azure subscription.

```powershell
python -m pytest -q
terraform init "-backend=false"
terraform validate
terraform test
```
