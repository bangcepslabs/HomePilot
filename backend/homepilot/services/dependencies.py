import hashlib
import json
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from homepilot.db.models import Service, ServiceDependency, ServiceObservation, utc_now

EMPTY_DEPENDENCY_FINGERPRINT = hashlib.sha256(b"[]").hexdigest()


def dependency_ids(session: Session, service_id: str) -> list[str]:
    return list(
        session.scalars(
            select(ServiceDependency.dependency_id)
            .where(ServiceDependency.service_id == service_id)
            .order_by(ServiceDependency.dependency_id)
        )
    )


def dependency_graph(session: Session) -> dict[str, set[str]]:
    graph = {service_id: set() for service_id in session.scalars(select(Service.id))}
    for service_id, dependency_id in session.execute(
        select(ServiceDependency.service_id, ServiceDependency.dependency_id)
    ):
        graph.setdefault(service_id, set()).add(dependency_id)
    return graph


def dependency_closure(graph: dict[str, set[str]], service_id: str) -> list[str]:
    found: set[str] = set()
    pending = list(graph.get(service_id, set()))
    while pending:
        current = pending.pop()
        if current in found:
            continue
        found.add(current)
        pending.extend(graph.get(current, set()) - found)
    return sorted(found)


def dependency_fingerprint(session: Session, service_id: str) -> str:
    graph = dependency_graph(session)
    reachable = set(dependency_closure(graph, service_id))
    edges = sorted(
        (source, target)
        for source in reachable | {service_id}
        for target in graph.get(source, set())
    )
    canonical = json.dumps(edges, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(canonical).hexdigest()


def dependency_blockers(session: Session, service_id: str) -> list[dict[str, str]]:
    """Return transitive prerequisites that are not freshly observed healthy."""
    graph = dependency_graph(session)
    blockers: list[dict[str, str]] = []
    for dependency_id in dependency_closure(graph, service_id):
        service = session.get(Service, dependency_id)
        if service is None:
            blockers.append({"id": dependency_id, "reason": "missing"})
            continue
        reason = None
        if not service.enabled:
            reason = "disabled"
        else:
            observation = session.scalar(
                select(ServiceObservation)
                .where(ServiceObservation.service_id == dependency_id)
                .order_by(ServiceObservation.observed_at.desc())
                .limit(1)
            )
            if observation is None:
                reason = "unobserved"
            elif utc_now() - observation.observed_at > timedelta(
                seconds=max(60, service.check_interval_seconds * 3)
            ):
                reason = "stale"
            elif observation.quality != "OBSERVED":
                reason = "untrusted_quality"
            elif observation.health_state != "HEALTHY":
                reason = observation.health_state.casefold()
        if reason:
            blockers.append({"id": dependency_id, "reason": reason})
    return blockers
