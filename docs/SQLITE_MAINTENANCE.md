# SQLite 유지보수와 검증

현재 운영 데이터베이스는 SQLite WAL 모드를 사용한다. DB 파일과 `-wal` 파일을 따로 측정해야 하며 WAL 크기는 checkpoint 후 줄 수 있다. `PRAGMA page_count`, `freelist_count`, `page_size`, `wal_checkpoint(PASSIVE|TRUNCATE)`를 관측한다. 쓰기 경쟁은 busy timeout과 짧은 batch transaction으로 관리한다.

전체 `VACUUM`을 주기 실행하지 않는다. 삭제 공간은 SQLite freelist 재사용을 우선한다. `VACUUM`이 필요하다는 근거가 생기면 백업, 여유 공간, 잠금/다운타임을 확인하고 별도 maintenance window에서 검토한다.

단위 테스트와 90분 연속 soak는 다른 증거다. 현재 page/freelist/WAL 전후 실측, checkpoint 전후 비교 및 동시 읽기 부하는 완료되지 않았다. soak artifact에 logical row count, DB bytes, WAL bytes, page count, freelist count, checkpoint 전후 크기를 별도로 저장한다.
