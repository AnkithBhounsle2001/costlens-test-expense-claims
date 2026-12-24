"""Checks on the Kubernetes manifests: nothing public, every container sized and locked down, and the pieces wired up."""
from pathlib import Path

import pytest
import yaml

K8S = Path(__file__).resolve().parents[1] / "k8s"


def objects():
    kustomization = yaml.safe_load((K8S / "kustomization.yaml").read_text(encoding="utf-8"))
    found = []
    for name in kustomization["resources"]:
        found += [o for o in yaml.safe_load_all((K8S / name).read_text(encoding="utf-8")) if o]
    return found


def by_kind(kind):
    return {o["metadata"]["name"]: o for o in objects() if o["kind"] == kind}


def pod_specs():
    for o in objects():
        if o["kind"] in ("Deployment", "StatefulSet", "Job"):
            yield o["metadata"]["name"], o["spec"]["template"]["spec"]
        elif o["kind"] == "CronJob":
            yield o["metadata"]["name"], o["spec"]["jobTemplate"]["spec"]["template"]["spec"]


def test_every_file_is_listed_in_the_kustomization():
    listed = set(yaml.safe_load((K8S / "kustomization.yaml").read_text(encoding="utf-8"))["resources"])
    assert listed == {p.name for p in K8S.glob("*.yaml")} - {"kustomization.yaml"}


def test_nothing_is_exposed_outside_the_cluster():
    for service in by_kind("Service").values():
        assert service["spec"].get("type", "ClusterIP") == "ClusterIP", service["metadata"]["name"]
    ingress = by_kind("Ingress")["claims"]
    assert ingress["spec"]["ingressClassName"] == "webapprouting.kubernetes.azure.com"


@pytest.mark.parametrize("name, spec", list(pod_specs()))
def test_containers_have_requests_memory_limits_and_no_root(name, spec):
    assert spec["securityContext"]["runAsNonRoot"] is True, name
    for container in spec["containers"]:
        resources = container["resources"]
        assert {"cpu", "memory"} <= set(resources["requests"]), name
        assert "memory" in resources["limits"], name
        assert container["securityContext"]["allowPrivilegeEscalation"] is False, name
        assert container["securityContext"]["capabilities"]["drop"] == ["ALL"], name


@pytest.mark.parametrize("name, spec", [(n, s) for n, s in pod_specs() if n != "claims-db"])
def test_app_containers_use_the_app_image_and_pull_secret(name, spec):
    assert spec["imagePullSecrets"] == [{"name": "acr-pull"}], name
    for container in spec["containers"]:
        assert container["image"] == "claims", name
        assert container["securityContext"]["readOnlyRootFilesystem"] is True, name


def test_worker_scales_on_the_queue_from_zero():
    scaled = by_kind("ScaledObject")["receipt-worker"]["spec"]
    assert (scaled["minReplicaCount"], scaled["maxReplicaCount"]) == (0, 3)
    assert scaled["triggers"][0]["type"] == "azure-queue"
    assert scaled["triggers"][0]["metadata"]["queueName"] == "receipt-jobs"
    assert "replicas" not in by_kind("Deployment")["receipt-worker"]["spec"]


def test_schedules_use_india_time():
    cronjobs = by_kind("CronJob")
    assert cronjobs["loadgen"]["spec"]["schedule"] == "* 9-18 * * 1-5"
    assert all(c["spec"]["timeZone"] == "Asia/Kolkata" for c in cronjobs.values())


def test_database_keeps_its_data_on_a_disk():
    database = by_kind("StatefulSet")["claims-db"]["spec"]
    assert database["volumeClaimTemplates"][0]["spec"]["resources"]["requests"]["storage"] == "8Gi"
