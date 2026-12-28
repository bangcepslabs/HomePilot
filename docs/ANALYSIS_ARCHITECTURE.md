# Phase 7-A 분석 아키텍처

기존 collector와 metric aggregation이 저장한 데이터를 별도 `analysis_loop`가 설정된 주기로 읽습니다. 실행은 FastAPI 요청 처리와 분리되어 `asyncio.to_thread`에서 동기 SQLite 작업을 수행합니다. 예외는 분석 엔진 상태에 기록하고 다른 API와 collector를 중단시키지 않습니다.

```text
HostMetric / HostMetricAggregate ─┐
ServiceObservation ───────────────┼─> Analysis Engine ─> AnalysisRun
ContainerMetric (optional) ──────┘                  ├─> AnomalyEvent
                                                    └─> TrendEstimate
Incident / ActionRequest ───────────────────────────> read-only statistics API
```

`/api/v1/analysis/*`는 관리자 인증을 요구합니다. 상태, 실행 이력, 페이지 제한이 있는 이상 목록, 추세 및 incident/recovery 통계를 제공합니다. 상관 보기 API는 지정 시간 범위의 사건 시각을 나열할 뿐 원인이나 종속성을 판정하지 않습니다. 알림과 자동 복구와는 연결하지 않습니다.

SQLite 결과 스키마는 Alembic revision `4a7c9d2e1f30`에서 추가됩니다. 분석 결과는 기존 운영 기록과 분리되어 있으며, resolved anomaly와 trend는 설정 보존기간 이후 매 실행에서 최대 500행씩 정리합니다. 대형 이력 전체를 요청마다 검색하는 동작을 피하고 원본 관측의 기존 인덱스를 사용합니다.

Phase 7-B가 소비할 수 있는 출력 계약은 버전이 붙은 `algorithm_version`, target/metric/source/scope, 관측 품질, 표본 수, baseline/value/deviation, 시간 창, trend slope와 선택적인 threshold ETA입니다. 비밀 값, 원시 HTTP 본문, 환경변수, 로그는 결과 모델에 포함하지 않습니다.
