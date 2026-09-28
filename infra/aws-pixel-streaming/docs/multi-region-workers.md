# Multi-Region Worker Fallback

The broker and cleanup Lambdas can launch GPU workers from an ordered region list. This is disabled by default so the current single-region deployment remains the active behavior until a maintenance window.

## Activation Model

Keep the default until fallback worker infrastructure is ready:

```hcl
enable_multi_region_workers = false
```

When enabled, the primary region is tried first, followed by `worker_region_fallbacks` in order. Launch failures caused by EC2 capacity or account quota are logged and retried in the next configured region. The same ordered list is used for user sessions (broker) and scheduled warm-pool launches (cleanup).

## Fallback Region Requirements

Each fallback region needs:

- a copied worker AMI for that region
- a launch template with the worker instance profile and user data
- public subnets that can assign public IPv4 addresses
- a worker security group that allows SSH debugging and Omniverse WebRTC ports
- enough `Running On-Demand G and VT instances` quota for the expected `g6e.xlarge` count

Example:

```hcl
enable_multi_region_workers = true
worker_region_fallbacks = [
  {
    region             = "eu-central-1"
    launch_template_id = "lt-..."
    ami_id             = "ami-..."
    subnet_ids         = ["subnet-...", "subnet-..."]
    security_group_ids = ["sg-..."]
  }
]
```

## Rollback

Set `enable_multi_region_workers = false` and run `terraform apply`. The Lambdas will ignore `WORKER_REGIONS_JSON` and use the existing single-region worker settings.
