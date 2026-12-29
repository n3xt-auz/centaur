# Centaur on GKE

Helm values and Kubernetes manifests for running Centaur on GKE with Secret
Manager, Cloud SQL, gVisor sandboxes and a public Gateway. They extend
[Deploying in Production](../../docs/pages/deploying-in-production.mdx).

These files have been rendered against the chart but not yet tested on a live
GKE cluster.

| Path | Contents |
|---|---|
| `settings.example.env` | Every value you need to fill in |
| `render.py` | Fills the templates and writes `rendered/` (ignored by git) |
| `templates/secrets/` | Namespace, Secret Manager store and synced Secrets |
| `templates/platform/` | Service accounts, storage, Gateway, health checks, Identity-Aware Proxy (IAP) and load balancer access |
| `templates/helm/` | Chart values |

The manifests assume Helm release `centaur` in namespace `centaur`.

## Before you start

Create these in Google Cloud:

- **A GKE Standard cluster** with private nodes, Cloud NAT, Dataplane V2, Workload Identity Federation, Gateway API and the Filestore CSI driver.
- **Two node pools:** a regular one for the control plane, and one with GKE Sandbox enabled and the label `workload=centaur-sandbox`.
- **Cloud SQL for PostgreSQL 16** with a private IP, and the databases described in [Use an External PostgreSQL](../../docs/pages/deploying-in-production.mdx#use-an-external-postgresql).
- **Centaur images** from one release, mirrored to a registry the nodes can read.
- **A pinned External Secrets Operator** that serves `external-secrets.io/v1`.
- **Google service accounts**, each allowing `roles/iam.workloadIdentityUser` for the Kubernetes service account shown:

  | Google service account | Kubernetes service account | Access |
  |---|---|---|
  | `centaur-eso` | `centaur/centaur-eso` | Secret Accessor on each secret below |
  | `centaur-control-plane` | `centaur/centaur-centaur-api-rs`, `centaur/centaur-proxy-sync` | Encrypt and decrypt with the KMS key |
  | `centaur-token-broker` | `centaur/centaur-token-broker` | Encrypt and decrypt with the KMS key |

- **Secret Manager secrets.** The names are the `remoteRef.key` values in `templates/secrets/`. See [Create the Infra Secret](../../docs/pages/deploying-in-production.mdx#2-create-the-infra-secret) for what each control-plane value should contain.
- **A global static IP, DNS records and a Certificate Manager map** for both host names.
- **An OAuth client for IAP**, with the people who may open the Console granted access.

## Render

```bash
cp deploy/gke/settings.example.env deploy/gke/settings.env
```

Fill in `settings.env`, then:

```bash
python3 deploy/gke/render.py
```

Rendering stops if a value is missing.

## Deploy

Replace `CONTEXT` with the cluster's kubectl context. Review `rendered/` first.

1. Create the Secrets and wait for them:

   ```bash
   kubectl --context CONTEXT apply -f deploy/gke/rendered/secrets/
   ```

   ```bash
   kubectl --context CONTEXT -n centaur wait --for=condition=Ready externalsecret --all --timeout=5m
   ```

2. Create the platform resources:

   ```bash
   kubectl --context CONTEXT apply -f deploy/gke/rendered/platform/
   ```

3. Install Centaur:

   ```bash
   helm dependency update contrib/chart
   ```

   ```bash
   helm upgrade --install centaur contrib/chart --kube-context CONTEXT --namespace centaur -f deploy/gke/rendered/helm/values.yaml
   ```

4. Confirm that IAP blocks an unauthorized visitor, then sign in to the Console.
5. Turn on KMS encryption for new writes, and keep using both files for later upgrades:

   ```bash
   helm upgrade centaur contrib/chart --kube-context CONTEXT --namespace centaur -f deploy/gke/rendered/helm/values.yaml -f deploy/gke/rendered/helm/values.kms-write.yaml
   ```

6. Run the checks below, then connect Slack.

## Verify

- Every `ExternalSecret` reports `Ready=True`.
- A sandbox's environment and files contain placeholders, not real credentials.
- From a sandbox, direct access fails: `curl --noproxy '*' --max-time 5 https://api.openai.com`. Without `--noproxy`, `curl` goes through iron-proxy.
- From a sandbox, metadata access fails both directly and through the proxy: `curl --max-time 5 http://169.254.169.254/`.
- An approved API call works through the proxy with an injected credential.
- The Slack bot answers `reply with exactly PONG`.

## Rotate credentials

Proxy credentials are environment variables, so an External Secrets refresh
does not update running pods. After adding a new secret version, wait for the
sync, restart the affected services and replace existing sandboxes before
revoking the old key. Never rotate the `IRON_CONTROL_AR_ENCRYPTION_*` values in
place.

## Check on the first cluster

- **IAP client secret:** `50-iap.yaml` stores it under the key `key`. Google's Gateway documentation does not state the key name, so confirm the policy attaches.
- **Filestore:** confirm the volume binds with private service access and that sandboxes can read the repo cache.
- **DNS and metadata:** if the cluster uses Cloud DNS or NodeLocal DNSCache, the chart's network policies may need an extra egress rule.
- **MCP:** `/mcp` is off because MCP clients cannot sign in through IAP.
- **Resource limits:** these are starting points, not measured values.

## Adding tools and models

For each new credential, update:

1. the secret in Secret Manager, with access granted to `centaur-eso`;
2. an entry in `templates/secrets/20-proxy.yaml`;
3. your network egress allowlist, if you use one.

Existing sandboxes do not receive the new credential until they are replaced.
