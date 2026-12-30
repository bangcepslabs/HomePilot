import { useState } from "react";
import type { OfficeService } from "./model";
import { officeRoles, safeDisplayName, useOfficePreferences, type CharacterPreference, type OfficeRole } from "./officePreferences";

const roleNames: Record<OfficeRole, string> = { operator: "운영 담당", engineer: "시스템 엔지니어", analyst: "분석 담당", archivist: "기록 담당", coordinator: "조정 담당" };
const palettes = [
  "셔츠와 넥타이", "안경과 갈색 재킷", "헤드셋과 수염", "금발과 보라색 블라우스", "검은 안경과 초록 니트", "헤드셋과 버건디 재킷",
  "수염과 남색 재킷", "빨간 머리와 초록 스카프", "둥근 안경과 넥타이", "땋은 머리와 자주색 치마", "백발과 둥근 안경", "히잡과 사원증",
  "아프로 헤어와 금색 귀걸이", "금발과 헤드폰", "단발과 보라색 니트", "묶은 머리와 파란 재킷", "분홍 머리와 검은 정장", "헤드셋과 남색 조끼",
  "모자와 스카프", "꽃무늬 재킷", "곱슬 수염과 초록 셔츠", "긴 곱슬 머리와 카키 바지", "요리사 복장", "보라색 안경과 웨이브 머리",
  "휠체어와 후드", "넓은 모자와 붉은 치마", "비니와 회색 재킷", "청록색 머리와 문신", "리본과 안경", "은빛 곱슬 머리와 아이보리 정장",
];

export default function OfficePreferencesPanel({ services }: { services: OfficeService[] }) {
  const getCharacter = useOfficePreferences((state) => state.getCharacter);
  const saveCharacter = useOfficePreferences((state) => state.saveCharacter);
  const setLook = useOfficePreferences((state) => state.setLook);
  const setDecorations = useOfficePreferences((state) => state.setDecorations);
  const setColumns = useOfficePreferences((state) => state.setColumns);
  const saveOrder = useOfficePreferences((state) => state.setOrder);
  const columns = useOfficePreferences((state) => state.columns);
  const reset = useOfficePreferences((state) => state.reset);
  const look = useOfficePreferences((state) => state.look);
  const decorations = useOfficePreferences((state) => state.decorations);
  const savedOrder = useOfficePreferences((state) => state.order);
  const [orderDraft, setOrderDraft] = useState<string[]>(savedOrder);
  const [orderEditing, setOrderEditing] = useState(false);
  const effectiveOrder = orderEditing ? orderDraft : savedOrder;
  const sorted = [...services].sort((a, b) => { const ai = effectiveOrder.indexOf(a.service.id); const bi = effectiveOrder.indexOf(b.service.id); return (ai < 0 ? 999 : ai) - (bi < 0 ? 999 : bi); });
  const [active, setActive] = useState(services[0]?.service.id ?? "");
  const [draft, setDraft] = useState<CharacterPreference>(() => getCharacter(services[0]?.service.id ?? "", services[0]?.service.name ?? "Operator"));
  const [draftId, setDraftId] = useState(services[0]?.service.id ?? "");
  const [editing, setEditing] = useState(false);
  const selected = services.find((item) => item.service.id === active) ?? services[0];
  const currentDraft = selected && draftId === selected.service.id ? draft : selected ? getCharacter(selected.service.id, selected.service.name) : draft;
  const move = (direction: -1 | 1) => {
    const index = sorted.findIndex((item) => item.service.id === selected?.service.id); const target = index + direction;
    if (index < 0 || target < 0 || target >= sorted.length) return;
    const next = [...sorted]; [next[index], next[target]] = [next[target]!, next[index]!]; setOrderDraft(next.map((item) => item.service.id)); setOrderEditing(true);
  };
  const save = () => { if (!selected) return; saveCharacter(selected.service.id, { ...currentDraft, name: safeDisplayName(currentDraft.name, selected.service.name) }); setEditing(false); };
  return <section className="office-preferences" aria-label="사무실 개인 설정" data-testid="office-preferences">
    <header><div><span className="eyebrow">이 브라우저에만 저장</span><h3>사무실 꾸미기</h3><p>표시 설정은 관측 대상이나 복구 정책에 영향을 주지 않습니다.</p></div><button className="button subtle-button" type="button" onClick={() => { reset(); setEditing(false); }}>기본값 복원</button></header>
    <div className="office-preference-global"><label>조명<select value={look} onChange={(event) => setLook(event.target.value as "FOLLOW_APP" | "DAY" | "NIGHT")}><option value="FOLLOW_APP">앱 테마 따르기</option><option value="DAY">낮</option><option value="NIGHT">밤</option></select></label><label>책상 열<select value={columns} onChange={(event) => setColumns(Number(event.target.value))}><option value="3">넓게 · 3열</option><option value="4">표준 · 4열</option><option value="5">조밀 · 5열</option></select></label><label className="office-check"><input type="checkbox" checked={decorations} onChange={(event) => setDecorations(event.target.checked)} /> 식물과 장식 표시</label><div className="office-order-actions"><span>책상 순서</span><button type="button" className="button subtle-button" disabled={!selected || !sorted.length || sorted[0]?.service.id === selected.service.id} onClick={() => move(-1)}>위로</button><button type="button" className="button subtle-button" disabled={!selected || sorted.at(-1)?.service.id === selected.service.id} onClick={() => move(1)}>아래로</button>{orderEditing && <><button type="button" className="button primary-button" onClick={() => { saveOrder(orderDraft); setOrderEditing(false); }}>저장</button><button type="button" className="button subtle-button" onClick={() => { setOrderDraft(savedOrder); setOrderEditing(false); }}>취소</button></>}</div></div>
    <div className="office-preference-grid"><label>편집할 캐릭터<select value={selected?.service.id ?? ""} onChange={(event) => { setActive(event.target.value); const next = services.find((item) => item.service.id === event.target.value); if (next) { setDraft(getCharacter(next.service.id, next.service.name)); setDraftId(next.service.id); } setEditing(false); }} aria-label="편집할 캐릭터">{sorted.map((item) => <option value={item.service.id} key={item.service.id}>{getCharacter(item.service.id, item.service.name).name}</option>)}</select></label>
      {selected && <div className="office-character-form"><label>화면 이름<input value={currentDraft.name} maxLength={32} onChange={(event) => { setEditing(true); setDraftId(selected.service.id); setDraft({ ...currentDraft, name: event.target.value.replace(/[<>]/g, "").slice(0, 32) }); }} /></label><label>담당 역할<select value={currentDraft.role} onChange={(event) => { setEditing(true); setDraftId(selected.service.id); setDraft({ ...currentDraft, role: event.target.value as OfficeRole }); }}>{officeRoles.map((role) => <option value={role} key={role}>{roleNames[role]}</option>)}</select></label><label>캐릭터 외형<select value={currentDraft.palette} onChange={(event) => { setEditing(true); setDraftId(selected.service.id); setDraft({ ...currentDraft, palette: Number(event.target.value) }); }}><option value={-1}>자동 배정</option>{palettes.map((name, index) => <option value={index} key={name}>{String(index + 1).padStart(2, "0")} · {name}</option>)}</select></label><label className="office-check"><input type="checkbox" checked={currentDraft.bubble} onChange={(event) => { setEditing(true); setDraftId(selected.service.id); setDraft({ ...currentDraft, bubble: event.target.checked }); }} /> 상태 말풍선 표시</label><label className="office-check"><input type="checkbox" checked={currentDraft.animation} onChange={(event) => { setEditing(true); setDraftId(selected.service.id); setDraft({ ...currentDraft, animation: event.target.checked }); }} /> 캐릭터 모션</label><div className="office-edit-actions"><button type="button" className="button primary-button" disabled={!editing} onClick={save}>저장</button><button type="button" className="button subtle-button" disabled={!editing} onClick={() => { setDraft(getCharacter(selected.service.id, selected.service.name)); setDraftId(selected.service.id); setEditing(false); }}>취소</button></div></div>}
    </div>
  </section>;
}
