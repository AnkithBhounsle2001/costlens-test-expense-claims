# Expense Claims

A small Kubernetes app used to test cloud cost reviews: staff submit expense claims with a receipt, a worker that scales
with a queue checks each receipt, and a nightly job writes a report.

| Branch | Cloud | Built with |
|---|---|---|
| [`azure`](../../tree/azure) | Azure: AKS, KEDA, PostgreSQL in the cluster, Azure Storage blobs and queue | Terraform and Kubernetes manifests |

An AWS version may follow on its own branch. Each branch has its own README with the architecture, setup and deployment
steps. Nothing is deployed from `main`.
