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
