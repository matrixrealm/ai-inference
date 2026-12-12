#!/usr/bin/env bash
# Steps 2-4 of the guide: check the NVIDIA driver, install k3s + Helm,
# install the NVIDIA GPU Operator. Run on the GPU VM (Ubuntu 22.04).
set -euo pipefail

# --- Step 2: driver check -------------------------------------------------
if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "nvidia-smi not found: installing a driver, then rebooting."
  echo "Reconnect and re-run this script after the reboot."
  sudo apt update && sudo apt -y upgrade
  sudo apt -y install ubuntu-drivers-common curl jq git
  sudo ubuntu-drivers install
  sudo reboot
  exit 0
fi
nvidia-smi
sudo apt -y install curl jq git
df -h /
echo "Confirm at least 80 GB of free disk before continuing."

# --- Step 3: k3s and Helm -------------------------------------------------
curl -sfL https://get.k3s.io | sh -s - --write-kubeconfig-mode 644
sudo k3s kubectl get nodes

mkdir -p ~/.kube
cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
grep -q 'KUBECONFIG=' ~/.bashrc || echo 'export KUBECONFIG=$HOME/.kube/config' >> ~/.bashrc
export KUBECONFIG=$HOME/.kube/config
# Skip the symlink if kubectl already exists on the box.
command -v kubectl >/dev/null 2>&1 || sudo ln -sf /usr/local/bin/k3s /usr/local/bin/kubectl
curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
kubectl get nodes
helm version

# --- Step 4: NVIDIA GPU Operator -----------------------------------------
# driver.enabled=false because the driver is already on the host. If your VM
# has no driver, remove that line and let the Operator install it.
helm repo add nvidia https://helm.ngc.nvidia.com/nvidia
helm repo update

helm install gpu-operator nvidia/gpu-operator \
  -n gpu-operator --create-namespace \
  --set driver.enabled=false \
  --set toolkit.env[0].name=CONTAINERD_CONFIG \
  --set toolkit.env[0].value=/var/lib/rancher/k3s/agent/etc/containerd/config.toml \
  --set toolkit.env[1].name=CONTAINERD_SOCKET \
  --set toolkit.env[1].value=/run/k3s/containerd/containerd.sock \
  --set toolkit.env[2].name=CONTAINERD_RUNTIME_CLASS \
  --set toolkit.env[2].value=nvidia \
  --set-string toolkit.env[3].name=CONTAINERD_SET_AS_DEFAULT \
  --set-string toolkit.env[3].value=true

echo "Watch the pods (3-10 min): kubectl get pods -n gpu-operator -w"
echo "Then verify the GPU in Kubernetes (Step 5) before deploying vLLM."
