# 과거 Docker 검증 환경 조사 및 정리 계획

조사일: 2026-12-22 (Windows 개발 Docker Desktop, context `desktop-linux`)

## 범위와 안전 조건

이 문서는 `docker ps`, `docker inspect`, `docker image ls`, `docker system df -v`, `docker builder du --verbose` 등 조회 명령으로 확보한 스냅샷을 기록합니다. 컨테이너, 이미지, 볼륨, 네트워크, 캐시를 삭제하거나 변경하지 않았습니다. BlogPilot, PublicHub, Immich 및 다른 서비스의 리소스는 정리 대상에 포함하지 않습니다.

Docker Desktop의 image `SHARED SIZE`는 다른 image와 공유되는 부분이며 `UNIQUE SIZE`도 단일 리소스 삭제 시 확보량을 보장하지 않습니다. 태그, 컨테이너 및 다른 이미지가 layer를 계속 참조할 수 있습니다. 컨테이너의 종료 코드와 8~16 KiB writable layer 크기는 기반 image/데이터 크기를 뜻하지 않습니다.

## 현재 사용량 스냅샷

| 종류 | 전체 | Docker가 표시한 reclaimable |
|---|---:|---:|
| Images | 44.75 GB | 15.3 GB |
| Containers | 224.7 MB | 1.606 MB |
| Local volumes | 12.17 GB | 9.426 GB |
| BuildKit cache | 27.87 GB | 21.44 GB |

BuildKit은 전역 공유 캐시입니다. `docker builder du --verbose`에는 여러 project의 오래된 layer가 섞여 있고 project 소유자를 일관되게 증명할 label이 없습니다. 이 조사에서 캐시를 특정 HomePilot 프로젝트에 귀속하거나 삭제량으로 계산하지 않습니다. 전역 reclaimable 값도 이번 정리 계획의 확보량에 더하지 않습니다.

## 프로젝트별 조사

볼륨 크기와 refs는 `docker system df -v` 기준입니다. 종료된 컨테이너도 남아 있어 대다수 named volume의 ref 수가 1입니다.

| Compose project | 컨테이너 상태 | 이미지 및 공유 레이어 | 전용 볼륨 | 네트워크 | 정리 계획과 예상 확보량 |
|---|---|---|---|---|---|
| `homepilot-phase11` | app 1개, `Exited (143)` 약 4일 전, writable 8.19 KiB | 컨테이너 image ID는 `3d8359...`, tag `homepilot:phase1-alpine-secured`(148 MB; shared 148.3 MB, unique 2.391 KiB). 연관 tag `homepilot:phase11-alpine`(148 MB; unique 2.404 KiB), `phase11-alpine-test`(237 MB; unique 912.1 KiB), `phase11-bookworm`(297 MB; unique 115.8 MB), `phase11-trixie`(293 MB; unique 117 MB). 다른 image와 공유됨. | `homepilot-phase11_data` 106.5 KiB, refs 1. `homepilot-phase11-old-db-copy` 110.6 KiB, refs 0, Compose label 없음 | `homepilot-phase11_private` 1개 | 오래된 환경이나 이전 DB 복사본인지 확인 전 보존. 승인 후 컨테이너·네트워크·data volume만 삭제해도 확인 가능한 상한은 약 107 KiB. `old-db-copy` 추가 111 KiB는 출처와 증거 여부 확인 및 별도 승인 필요. 이미지 상한은 관련 unique 합 약 234 MB이나, 실제 확보량은 다른 tag/참조 확인 후에만 계산 가능. |
| `homepilot-phase2` | app 1개, `Exited (143)` 약 4일 전, writable 8.19 KiB | 컨테이너 기록 image ID `71f7...`는 현재 tag 표에서 직접 대응 tag 확인 안 됨. tag `homepilot:phase2`(149 MB; shared 147.8 MB, unique 718.6 KiB), `homepilot-test:phase2`(237 MB; shared 235.8 MB, unique 1.705 MB)는 다른 Phase image와 대부분 공유됨. | `homepilot-phase2_data` 483.3 KiB, refs 1 | `homepilot-phase2_private` 1개 | 과거 DB 증거 확인 후 project 리소스 정리 검토. volume 최대 약 483 KiB. 관련 image unique 합 표시는 약 2.4 MB이나 다른 참조가 있으면 회수되지 않음. |
| `homepilot-phase2-soak` | app 1개, `Exited (143)` 약 4일 전, writable 8.19 KiB. 이름 기반 health fixture 1개는 `Exited (137)` | app image ID `71f7...` tag 대응 불명. `python:3.13.18-alpine3.25` 70.6 MB 기반 health fixture image는 다른 검증 컨테이너 3개가 공유. | `homepilot-phase2-soak_data` 434.2 KiB, refs 1 | `homepilot-phase2-soak_private` 1개 | soak 증거를 보존한 뒤 project 전용 리소스만 정리 검토. volume 최대 약 434 KiB. Python image는 공유이므로 삭제로 계산하지 않음. |
| `homepilot-phase2-final` | app 1개, `Exited (143)` 약 4일 전, writable 8.19 KiB | `homepilot:phase2` 149 MB; shared 147.8 MB, unique 718.6 KiB. `phase2-soak-final`과 같은 image ID를 참조함. | `homepilot-phase2-final_data` 147.5 KiB, refs 1 | `homepilot-phase2-final_private` 1개 | final 검증 증거 확인 후 project 리소스 정리 검토. volume 최대 약 148 KiB. image layer는 다른 project가 공유하므로 단독 확보량은 불확실. |
| `homepilot-phase2-soak-final` | app 1개, `Exited (143)` 약 4일 전, writable 16.4 KiB | `homepilot:phase2`와 같은 149 MB image ID; 공유 layer | `homepilot-phase2-soak-final_data` 503.8 KiB, refs 1. 과거 보고 기준 임시 인증정보가 남아 있을 가능성 있음 | `homepilot-phase2-soak-final_private` 1개 | **보존 우선.** 데이터에 임시 인증정보가 남았는지 폐기/정리 상태가 확인되지 않았으므로 볼륨을 삭제 후보로 승인 요청하지 않음. 파일 내용을 열거나 인증정보를 재사용하지 않음. 확인 후 별도 정리 승인 필요. 최대 표기량 504 KiB. |
| `homepilot-phase2-1` | app 1개, `Exited (143)` 약 28시간 전, writable 8.19 KiB. 컨테이너 image ID `3687...`의 현 tag 대응 불명 | 관련 image tag: `homepilot:phase2-1` 149 MB(shared 147.8 MB, unique 851.4 KiB), `homepilot-test:phase2-1` 239 MB(unique 3.578 MB), `homepilot-test:phase21-resume-local` 239 MB(unique 3.696 MB), `homepilot-test:phase21-final-local` 239 MB(unique 3.69 MB), `homepilot:phase21-final-local` 및 `homepilot-collector:phase21-final-local`은 같은 149 MB image ID(각 tag를 지워도 다른 tag가 남으면 layer 회수 없음). | `homepilot-phase2-1_data` 147.5 KiB, refs 1. 이름만 맞는 `homepilot-phase2-1-trivy-cache` 2.019 GB, refs 0, Compose label 없음 | `observer`, `private` 2개 | data volume과 컨테이너는 검증 증거/DB 확인 후 정리 검토(최대 약 148 KiB). 2.019 GB cache는 이름만으로 출처를 단정할 수 없어 별도 보존·출처 확인 대상. 관련 images의 unique 합은 약 12 MB 수준이나 image ID가 다른 작업과 공유될 수 있어 확정 확보량 아님. |
| `homepilot-phase3` | app 1개, `Exited (143)` 약 17시간 전, writable 8.19 KiB. container image ID `8d668...` tag 대응 불명 | `homepilot:phase3` 150 MB(shared 148.5 MB, unique 1.193 MB)는 Phase 4 컨테이너도 참조. `homepilot-test:phase3` 456 MB(shared 235.8 MB, unique 220.2 MB), container refs 0. | `homepilot-phase3_data` 192.5 KiB, refs 1 | `observer`, `private` 2개 | Phase 3 결과 재현 필요성 확인 후 보류 또는 정리 승인 요청. Phase 4가 공유하는 `homepilot:phase3` image는 함께 삭제하지 않음. phase3 test image의 unique 220.2 MB가 가장 큰 개별 이미지 후보이나, 다른 tag/reference 재확인 필요. |
| `homepilot-phase4-verification` | app 1개, `Exited (143)` 약 2시간 전, writable 8.19 KiB. 조사 시 실행 중 컨테이너는 없음 | container는 `homepilot:phase3` image를 참조(Phase 3와 공유). 별도 `homepilot:phase4-verification-local` 151 MB(shared 148.5 MB, unique 1.974 MB), container refs 0 | `homepilot-phase4-verification_data` 208.9 KiB, refs 1 | `observer`, `private` 2개 | **이번 정리에서 제외.** 현재 비가동이지만 가장 최근 Phase 4 검증 데이터와 실제 API polling 증거 연결을 확인하기 전까지 보존. 이후 별도 승인 시 volume 최대 약 209 KiB와 별도 image의 unique 약 2 MB가 이론 상한이며, phase3 image는 공유라 제외. |

추가로 이름 기반 `phase2-health-fixture`, `phase2-soak-health`, `phase2-soak-health-final` 컨테이너가 각각 `Exited (137)` 상태이며 각 writable layer는 약 4.1 KiB입니다. Compose project label은 없고 공용 Python Alpine image를 공유합니다. 생성 기록과 테스트 결과 소유를 확인하지 못했으므로 삭제 계획을 확정하지 않습니다.

## 증거 보존 확인 항목

- Git에 있는 Phase 보고서 및 workflow 결과 기록은 Docker resource 삭제와 독립적으로 보존됩니다.
- Phase 4 스크린샷, 렌더링 JSON, API polling 결과 및 WebM은 `artifacts/verification/phase4/` 아래의 로컬 검증 증거입니다. 현재 ignore 규칙에 걸릴 수 있으므로 다른 시스템에서 자동 보존되는 것으로 간주하지 않습니다. 정리 승인 전에 파일 존재, 읽기 가능, 필요한 백업 여부를 별도 확인합니다.
- 과거 Phase의 Actions artifact가 아직 보존되는지, 외부 만료 정책이 적용되는지 이번 조사에서는 확인하지 않았습니다. 로컬 Docker 리소스 삭제 전에 필요한 증거를 적절한 위치에 보존합니다.
- `homepilot-phase2-soak-final_data`는 과거 임시 credential 보존 가능성이 있으므로 volume을 유지하고 사용하지 않습니다. 기존 `homepilot-phase11-old-db-copy`도 데이터 의미를 확인하기 전 유지합니다.

## 단계별 삭제 후보와 안전한 예상 확보량

1. **보존 상태 확인:** 위 증거 경로와 각 DB volume의 필요 여부를 검토합니다. 인증정보가 남았을 가능성이 있는 볼륨은 해당 인증정보 정리 상태를 확인하기 전 계속 제외합니다.
2. **소유 확인:** 현재 Compose labels와 container image IDs로 project를 다시 대조합니다. 이름만 비슷한 리소스와 공유 image/cache를 제외합니다.
3. **승인 요청:** 컨테이너 ID/name, project 네트워크, 볼륨 이름, image ID/tag를 구체적으로 나누고, 재확인된 `docker system df -v` 예상치를 제시합니다. 이 계획에서는 실제 삭제하지 않습니다.
4. **승인 뒤에만 실행:** 해당 project에 한정된 명령 또는 exact resource ID를 사용합니다. 삭제 뒤 `docker system df -v`로 실제 변화를 검증하고 BlogPilot/PublicHub/Immich 리소스 상태와 이름이 대상에 포함되지 않았음을 확인합니다. 전체 prune 명령은 어떤 경우에도 사용하지 않습니다.

현재 명확하게 refs 0으로 보이는 두 HomePilot 이름 기반 volume은 `homepilot-phase2-1-trivy-cache` 2.019 GB와 `homepilot-phase11-old-db-copy` 110.6 KiB입니다. 다만 둘 다 Compose project label이 없고 내용/소유가 확정되지 않아 **정리 승인 후보**일 뿐, 안전한 삭제 대상으로 확정하지 않았습니다. 나머지 Compose data volume은 중지 컨테이너 refs가 있어 컨테이너를 먼저 처리해야 하며, 표시된 용량은 볼륨별 예상 상한입니다. 다른 0-ref 볼륨이나 전역 image/cache를 삭제 후보에 추가하지 않았습니다.

## 결론

8개 project에 실행 중인 컨테이너는 없었습니다. 종료된 컨테이너 writable layer는 매우 작고, 과거 프로젝트에서 측정 가능한 안전 후보는 주로 data volume과 이미지 unique layer입니다. 그러나 검증 증거, 공유 image, unresolved temp credential 및 Compose 밖 volume의 소유 불확실성 때문에 이번에는 리소스를 하나도 지우지 않았습니다. 큰 BuildKit cache는 프로젝트별 산정이 불가하여 제외했습니다. 삭제 승인은 이후 정확한 목록·예상 공간 회수량과 함께 별도로 받아야 합니다.

## 승인된 정리 결과

정리 승인 후 삭제 직전 상태를 다시 확인했습니다. `homepilot-phase4-verification` Compose project와 앱 컨테이너는 `exited(1)` / `Exited (143)`였고, 해당 SHA의 기본 CI와 Docker 통합 workflow도 모두 완료 상태였습니다. 따라서 현재 실행 중인 Phase 4 검증은 없었지만 Phase 4 컨테이너·이미지·볼륨·네트워크는 계속 보호했습니다.

삭제 직전에는 승인 대상 7개 Compose project의 컨테이너가 이미 모두 사라져 있었습니다. Phase 2 health fixture 3개도 존재하지 않았습니다. 이 컨테이너들은 이번 정리 명령으로 제거하지 않았으며, 언제/누가 제거했는지는 확인할 수 없습니다. 보존된 Phase 4 앱이 현재 전체 목록에서 유일한 HomePilot 컨테이너였습니다.

확인 후 삭제한 리소스:

- project label과 mount 참조가 없는 named volume 7개: `homepilot-phase11_data`, `homepilot-phase2_data`, `homepilot-phase2-soak_data`, `homepilot-phase2-final_data`, `homepilot-phase2-soak-final_data`, `homepilot-phase2-1_data`, `homepilot-phase3_data`
- 참조가 0인 이름 기반 volume 2개: `homepilot-phase11-old-db-copy`, `homepilot-phase2-1-trivy-cache`
- Compose project label이 승인 대상과 일치하고 endpoint가 0인 전용 network 9개: phase11 private, phase2 private, phase2-soak private, phase2-final private, phase2-soak-final private, phase2-1 observer/private, phase3 observer/private
- 컨테이너 참조가 없고 Phase 4 image가 아닌 image tag 14개: `homepilot:phase11-alpine-test`, `homepilot:phase11-alpine`, `homepilot:phase11-bookworm`, `homepilot:phase11-trixie`, `homepilot:phase1-alpine-secured`, `homepilot:phase2`, `homepilot-test:phase2`, `homepilot:phase2-1`, `homepilot-test:phase2-1`, `homepilot:phase21-final-local`, `homepilot-collector:phase21-final-local`, `homepilot-test:phase21-final-local`, `homepilot-test:phase21-resume-local`, `homepilot-test:phase3`. `phase21-final-local` 앱/Collector 두 tag는 같은 image ID여서 image object 13개가 제거됐습니다. 다른 tag가 참조하는 공통 layer는 남겼습니다.

`homepilot-phase2-soak-final_data`는 read-only 검사에서 파일 2개(총 503,840 bytes), SQLite DB 1개와 `.phase2-test-credential` 32-byte 파일이 확인됐습니다. 파일 내용은 출력하거나 재사용하지 않았습니다. 이 볼륨은 이름과 Compose label상 격리 테스트 데이터였고 검증 JSON/스크린샷은 별도 `artifacts/verification/phase4/` 경로에 존재해 볼륨을 삭제했습니다. 이에 해당 local test 계정 DB 및 파일 credential은 함께 폐기됐습니다. 이 파일이 별도 위치에 복사되었는지 여부는 검사하거나 단정할 수 없습니다.

`homepilot-phase11-old-db-copy`는 Compose project label이 없었습니다. HomePilot Phase 11 old DB copy라는 volume 이름, 내부 파일이 SQLite 110,592 bytes 하나뿐인 점, refs 0 및 모든 container mount 참조 0을 근거로 과거 test copy로 분류해 삭제했습니다. 이 DB의 row 값은 읽지 않았습니다. `homepilot-phase2-1-trivy-cache`도 refs 0이었습니다. read-only mount에서 `db/trivy.db`(2,017,984,512 bytes), `db/metadata.json`(153 bytes), `fanal/fanal.db`(524,288 bytes) 세 파일만 확인되어 재생성 가능한 취약점 DB cache로 판정해 삭제했습니다.

보호된 리소스와 증거:

- `homepilot-phase4-verification` app, `_data` volume, observer/private network, `homepilot:phase3` runtime image와 `homepilot:phase4-verification-local` image tag는 유지했습니다. Phase 4 app의 `_data` volume ref는 1로 확인됐습니다.
- Phase 4 실제 API polling JSON이 존재하고 스크린샷 15개가 남아 있음을 확인했습니다. 다른 Phase 4 JSON, CI logs, SBOM, Gitleaks 결과와 video도 기존 경로에 그대로 두었습니다.
- `blogpilot_app`은 healthy 상태, PublicHub test Maven/DB는 실행 중, `mssql-new`는 실행 중이었습니다. 정리 전후 동일한 상태였습니다. 중지된 PublicHub 컨테이너도 변경하지 않았습니다.
- 대상 image 외의 `homepilot:phase1`, phase1 test/remediated/local image 등은 이 승인된 대상과의 소유 관계를 입증하지 못해 유지했습니다.

## 정리 전후 실제 측정

`docker system df` 즉시 삭제 직전 값과 정리 후 값입니다. GB/MB는 Docker CLI 표기입니다.

| 항목 | 삭제 직전 | 정리 후 | 변화 |
|---|---:|---:|---:|
| Images | 96개, 35.85 GB; reclaimable 15.58 GB | 83개, 35.30 GB; reclaimable 15.35 GB | image object 13개 감소, 약 0.55 GB 감소 |
| Containers | 7개, 224.6 MB | 7개, 224.6 MB | 변동 없음. 승인 대상 과거 container는 정리 전 이미 없음 |
| Local volumes | 32개, 12.17 GB; reclaimable 9.428 GB | 23개, 10.15 GB; reclaimable 7.407 GB | volume 9개 감소, 약 2.02 GB 감소 |
| Build cache | 670개, 16.65 GB; reclaimable 10.22 GB | 670개, 16.65 GB; reclaimable 10.45 GB | cache layer 제거 없음. reclaimable 표시만 변동 |

Windows G: 여유 공간은 정리 직전 318,336,167,936 bytes, 정리 후 318,336,516,096 bytes로 약 348,160 bytes(0.33 MiB) 늘었습니다. Docker Desktop Linux VM 내부 Docker accounting에서는 약 2.57 GB가 감소했지만 호스트 파일 시스템 여유 공간에는 거의 반영되지 않았습니다. Docker Desktop backing disk가 sparse/가상 디스크로 관리되는 영향으로 보이나, 이 실행에서 원인까지 입증하지는 않았습니다. backing disk를 직접 compact/delete하지 않았습니다.

이 정리 작업 전 최초 조사 중 Docker accounting이 Images 44.75 GB / Build Cache 27.87 GB였으나, 삭제 직전 스냅샷은 Images 35.85 GB / Build Cache 16.65 GB였습니다. 이 차이는 명시적 cleanup 명령 실행 전에 나타났고 원인을 확인하지 못했습니다. 이 문서의 정리 전후 수치는 바로 삭제 직전과 직후 스냅샷만 비교하며, 앞선 변화는 이번 승인 정리 결과로 귀속하지 않습니다.

정리 전후 실행 중 서비스는 `blogpilot_app` healthy, PublicHub test Maven 및 DB Up, `mssql-new` Up으로 동일했습니다. Compose 목록에서도 `homepilot-phase4-verification`은 exited 상태로 남아 있고 BlogPilot/PublicHub 상태는 변경되지 않았습니다.

## BuildKit 캐시 조사 결과와 향후 안전한 방법

현재 Docker Desktop Buildx builder(`desktop-linux`)에서 `docker buildx du`는 670개 cache record를 표시했습니다: `regular` 626개, `source.local` 43개, `frontend` 1개. 모든 record는 Buildx에서 reclaimable로 표시됐고 192개는 `shared=true`였습니다. 최종 조사 당시 last-use는 약 11분 전부터 약 3개월 전까지 분포했습니다. 두 builder instance(`default`, `desktop-linux`)는 실행 상태였고, BuildKit 작업의 실행 중 여부는 Docker system df의 `Build Cache ACTIVE 0` 외에 별도 확인되지 않았습니다. cache descriptions와 최근 활동에는 여러 프로젝트의 build command 흔적이 있어 project 전용으로 안전하게 분리할 수 없습니다.

이전 조사에서 global reclaimable은 21.44 GB였지만 이번 cleanup 직전에는 10.22 GB, 직후 10.45 GB로 표시됐습니다. `docker buildx du` record 수와 전체 cache 크기는 정리 전후 동일했고 Build cache 삭제는 실행하지 않았습니다. 최초 조사와 정리 직전 사이의 감소 원인은 확인되지 않았으므로 이 차이를 이번 cleanup의 확보량으로 계산하지 않습니다.

Docker 문서상 `docker buildx prune`의 `until` filter는 선택한 builder에서 지정 기간보다 오래 사용되지 않은 record에 적용되고 builder를 지정할 수 있습니다. 다만 현재 builder cache는 여러 프로젝트가 공유하고 project 소유 label이 없으므로 `until=30d` 같은 기간 필터도 다른 프로젝트의 오래된 재사용 cache를 지울 수 있습니다. 따라서 현재 shared builder에서는 기간 기반 prune이 안전한 정리 방법으로 입증되지 않았고 이번에는 실행하지 않았습니다. 향후 별도 승인 후 격리 전용 builder를 만들고, 그 builder의 `docker buildx du` 및 사용 주체를 확인한 다음 보존기간 filter를 적용하는 방법이 안전한 후보입니다. [Buildx prune filter](https://docs.docker.com/reference/cli/docker/buildx/prune/), [BuildKit garbage collection](https://docs.docker.com/build/cache/garbage-collection/)
