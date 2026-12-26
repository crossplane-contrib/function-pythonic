from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from . import (
        composite,
        protobuf,
    )


def resource_ready(resource: composite.Resource) -> protobuf.Value | None:
    if not resource.observed:
        return None
    return _checks.get(
        (resource.observed.apiVersion, resource.observed.kind), _check_default
    ).ready(resource)


class ReadyCondition:
    def ready(self, resource: composite.Resource) -> protobuf.Value | None:
        ready = resource.conditions.Ready
        if not ready._get_condition():
            return None
        if ready.status:
            return resource.observed.metadata.name
        if ready.reason:
            return resource.status.notReadyCondition[ready.reason]
        return resource.status.notReadyCondition


_checks: dict[tuple, Check] = {}
_check_default = ReadyCondition()


class Check:
    @classmethod
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if hasattr(cls, "apiVersion"):
            _checks[(cls.apiVersion, cls.__name__)] = cls()

    def ready(self, resource: composite.Resource) -> protobuf.Value | None:
        raise NotImplementedError()


class AlwaysReady(Check):
    def ready(self, resource: composite.Resource) -> protobuf.Value:
        return resource.observed.metadata.name


class ClusterRole(AlwaysReady):
    apiVersion = "rbac.authorization.k8s.io/v1"


class ClusterRoleBinding(AlwaysReady):
    apiVersion = "rbac.authorization.k8s.io/v1"


class ConfigMap(AlwaysReady):
    apiVersion = "v1"


class CronJob(Check):
    apiVersion = "batch/v1"

    def ready(self, resource: composite.Resource) -> protobuf.Value:
        if resource.observed.spec.suspend and len(resource.observed.spec.suspend):
            return resource.observed.metadata.name
        if not resource.status.lastScheduleTime:
            return resource.status.lastScheduleTime
        if len(resource.status.active):
            return resource.observed.metadata.name
        if not resource.status.lastSuccessfulTime:
            return resource.status.lastSuccessfulTime
        if str(resource.status.lastSuccessfulTime) < str(
            resource.status.lastScheduleTime
        ):
            return resource.status.successfulBeforeSchedule
        return resource.observed.metadata.name


class DaemonSet(Check):
    apiVersion = "apps/v1"

    def ready(self, resource: composite.Resource) -> protobuf.Value:
        scheduled = resource.status.desiredNumberScheduled
        if not scheduled:
            return scheduled
        for field in ("numberReady", "updatedNumberScheduled", "numberAvailable"):
            value = resource.status[field]
            if not value:
                return value
            if scheduled != value:
                return resource.status[f"{field}NotScheduled"]
        return resource.observed.metadata.name


class Deployment(Check):
    apiVersion = "apps/v1"

    def ready(self, resource: composite.Resource) -> protobuf.Value:
        replicas = resource.observed.spec.replicas or 1
        for field in ("updatedReplicas", "availableReplicas"):
            value = resource.status[field]
            if not value:
                return value
            if replicas != value:
                return resource.status[f"{field}NotReplicas"]
        available = resource.conditions.Available
        if not available:
            return resource.status.notAvailable
        if not available.status:
            if available.reason:
                return resource.status.notAvailable[available.reason]
            return resource.status.notAvailable
        return resource.observed.metadata.name


class HorizontalPodAutoscaler(Check):
    apiVersion = "autoscaling/v2"

    def ready(self, resource: composite.Resource) -> protobuf.Value:
        for type in (
            "FailedGetScale",
            "FailedUpdateScale",
            "FailedGetResourceMetric",
            "InvalidSelector",
        ):
            if resource.conditions[type].status:
                return resource.status[f"is{type}"]
        for type in ("ScalingActive", "ScalingLimited"):
            if resource.conditions[type].status:
                return resource.observed.metadata.name
        return resource.status.notScalingActiveOrLimited


class Ingress(Check):
    apiVersion = "networking.k8s.io/v1"

    def ready(self, resource: composite.Resource) -> protobuf.Value:
        if not len(resource.status.loadBalancer.ingress):
            return resource.status.noLoadBalancerIngresses
        return resource.observed.metadata.name


class Job(Check):
    apiVersion = "batch/v1"

    def ready(self, resource: composite.Resource) -> protobuf.Value:
        for type in ("Failed", "Suspended"):
            if resource.conditions[type].status:
                return resource.status[f"is{type}"]
        complete = resource.conditions.Complete
        if not complete:
            return resource.status.notComplete
        if not complete.status:
            if complete.reason:
                return resource.status.notComplete[complete.reason]
            return resource.status.notComplete
        return resource.observed.metadata.name


class Namespace(AlwaysReady):
    apiVersion = "v1"


class PersistentVolumeClaim(Check):
    apiVersion = "v1"

    def ready(self, resource: composite.Resource) -> protobuf.Value:
        if resource.status.phase != "Bound":
            return resource.status.phaseNotBound
        return resource.observed.metadata.name


class Pod(Check):
    apiVersion = "v1"

    def ready(self, resource: composite.Resource) -> protobuf.Value:
        if resource.status.phase == "Succeeded":
            return resource.observed.metadata.name
        if (
            resource.status.phase == "Running"
            and resource.observed.spec.restartPolicy == "Always"
            and resource.conditions.Ready.status
        ):
            return resource.observed.metadata.name
        return resource.status.notSucceededOrRunning


class ReplicaSet(Check):
    apiVersion = "apps/v1"

    def ready(self, resource: composite.Resource) -> protobuf.Value:
        if int(resource.status.observedGeneration) < int(
            resource.observed.metadata.generation
        ):
            return resource.status.priorObservedGeneration
        if resource.conditions.ReplicaFailure.status:
            if resource.conditions.ReplicaFailure.reason:
                return resource.status.isReplicaFailure[
                    resource.conditions.ReplicaFailure.reason
                ]
            return resource.status.isReplicaFailure
        if int(resource.status.availableReplicas) < int(
            resource.observed.spec.replicas or 1
        ):
            return resource.status.tooFewAvailableReplicas
        return resource.observed.metadata.name


class Role(AlwaysReady):
    apiVersion = "rbac.authorization.k8s.io/v1"


class RoleBinding(AlwaysReady):
    apiVersion = "rbac.authorization.k8s.io/v1"


class Secret(AlwaysReady):
    apiVersion = "v1"


class Service(Check):
    apiVersion = "v1"

    def ready(self, resource: composite.Resource) -> protobuf.Value:
        if resource.observed.spec.type != "LoadBalancer":
            return resource.observed.metadata.name
        if not len(resource.status.loadBalancer.ingress):
            return resource.status.noLoadBalancerIngresses
        return resource.observed.metadata.name


class ServiceAccount(AlwaysReady):
    apiVersion = "v1"


class StatefulSet(Check):
    apiVersion = "apps/v1"

    def ready(self, resource: composite.Resource) -> protobuf.Value:
        replicas = resource.observed.spec.replicas or 1
        for field in ("readyReplicas", "currentReplicas"):
            value = resource.status[field]
            if not value:
                return value
            if replicas != value:
                return resource.status[f"{field}NotReplicas"]
        for field in ("currentRevision", "updateRevision"):
            value = resource.status[field]
            if not value:
                return value
        if resource.status.currentRevision != resource.status.updateRevision:
            return resource.status.currentRevisionNotUpdateRevision
        return resource.observed.metadata.name
