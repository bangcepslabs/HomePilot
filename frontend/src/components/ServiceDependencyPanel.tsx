import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Badge, Card, CardHeading, ErrorState, Loading } from "./ui";

export function ServiceDependencyPanel({ serviceId }: { serviceId: string }) {
  const client = useQueryClient();
  const graph = useQuery({ queryKey: ["service-dependencies", serviceId], queryFn: () => api.serviceDependencies(serviceId) });
  const services = useQuery({ queryKey: ["services", "dependency-editor"], queryFn: () => api.services(100) });
  const [draftRequires, setDraftRequires] = useState<string[] | null>(null);
  const [message, setMessage] = useState("");
  const requires = draftRequires ?? graph.data?.requires.map((item) => item.id) ?? [];
  const save = useMutation({
    mutationFn: () => api.replaceServiceDependencies(serviceId, requires),
    onSuccess: async () => {
      setDraftRequires(requires);
      setMessage("의존 관계를 저장했습니다. 자동 복구는 모든 선행 서비스가 최신 HEALTHY일 때만 평가됩니다.");
      await client.invalidateQueries({ queryKey: ["service-dependencies", serviceId] });
      await client.invalidateQueries({ queryKey: ["recovery-policies"] });
    },
    onError: (error: Error) => setMessage(error.message),
  });
  if (graph.isPending || services.isPending) return <Card><Loading /></Card>;
  if (graph.isError) return <Card><ErrorState detail={graph.error.message} /></Card>;
  if (services.isError) return <Card><ErrorState detail={services.error.message} /></Card>;
  const serviceNames = new Map(services.data.items.map((item) => [item.id, item.name]));
  const dependencyStates = new Map(graph.data.requires.map((item) => [item.id, item.health_state]));
  return <Card className="service-dependency-panel">
    <CardHeading eyebrow="서비스 관계" title="필수 선행 서비스" action={<Badge value={graph.data.dependencies_ready ? "READY" : "BLOCKED"} />} />
    <p className="field-help">선택한 서비스가 먼저 정상이어야 합니다. 관측이 없거나 오래됐거나 HEALTHY가 아니면 자동 복구 작업 생성을 차단합니다.</p>
    <div className="dependency-flow" aria-label="서비스 의존 관계">
      <strong>{serviceNames.get(serviceId) ?? serviceId}</strong><span aria-hidden="true">requires ←</span>
      {requires.length ? requires.map((id) => <span className="dependency-node" key={id}>{serviceNames.get(id) ?? id} · {dependencyStates.get(id) ?? "UNKNOWN"}</span>) : <span className="field-help">선행 서비스 없음</span>}
    </div>
    <div className="service-dependency-options">
      {services.data.items.filter((item) => item.id !== serviceId).map((item) => <label key={item.id}>
        <input type="checkbox" checked={requires.includes(item.id)} onChange={(event) => setDraftRequires(event.target.checked ? [...requires, item.id] : requires.filter((id) => id !== item.id))} />
        <span><strong>{item.name}</strong><small>{item.id} · {item.enabled ? item.health_state : "DISABLED"}</small></span>
      </label>)}
    </div>
    {graph.data.blockers.length > 0 && <div className="dependency-blockers"><strong>자동 복구 차단 근거</strong>{graph.data.blockers.map((blocker) => <span key={`${blocker.id}:${blocker.reason}`}>{blocker.id}: {blocker.reason}</span>)}</div>}
    {graph.data.required_by.length > 0 && <div className="field-help">이 서비스를 필요로 하는 항목: {graph.data.required_by.map((item) => item.name).join(", ")}</div>}
    {message && <p className="field-help" role="status">{message}</p>}
    <button className="button subtle-button" disabled={save.isPending || requires.length > 50} onClick={() => save.mutate()}>{save.isPending ? "저장 중…" : "의존 관계 저장"}</button>
  </Card>;
}
