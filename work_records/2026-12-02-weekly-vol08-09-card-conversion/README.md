# WEEKLY VOL.08·09 → HUB 카드 작업 기록 (2판)

- 작업: SBTL WEEKLY VOL.08(49건)·VOL.09(57건) 기사를 HUB 카드로 옮김. 확정 목록 105장(VOL.08 45장, VOL.09 60장).
- 사용 스킬: make-sbtl-news-cards v2.3, sbtl-house-style. 정식 회차가 아닌 발행본 변환 작업.
- 기준 저장소: ihyowoen/SBTL_HUB main 963e239e1ed97ef6dd221a828c5f2c6964a4c300, data/cards.full.json 1,676장(해시 앞자리 d22f0d4e39e035b9). 읽기만 했고 저장소에는 쓰지 않음.
- 상태(2026-12-02 22:00 KST): 8장 독립 검토 승인, 사용자 확인 대기. 97장 대기. 게시 승인과 인계는 아직 없음. 율촌화학 3분기 IR은 사용자 허락을 받아 직접 확인해 반영함.

## 파일

| 파일 | 내용 |
|---|---|
| batch_1_2_cards.md | 8장 읽기용 문서(최신) |
| cards_b1_v5.json | 1차 묶음 5장(최신. v4 검토 승인 뒤 각주 한 문장 교정) |
| cards_b2_v3.json | 2차 묶음 3장(최신, 검토 승인 판) |
| 이전 판 | Drive 폴더 06_WEEKLY_VOL08_09_TO_HUB_CARDS_20261202에 보관(cards_b1_v1~v4, cards_b2_v1~v2) |
| review_record_b1_b2.json | 검토 회차별 판정, 남은 경미 지적, 기존 카드 정정 후보, 열지 못한 자료 |
| card_plan.json | 105장 계획표(카드 ID, 발행본 기사, 상태) |
| selection_record.json | 삭제·유지 결정 기록 |
| HASHES.txt | 파일별 SHA-256 |

이 폴더는 작업 기록이다. docs/** 는 문서 등록부(lifecycle registry)가 잠가 둔 경로라서 기록은 저장소 최상위 work_records/ 에 둔다. HUB 카드 데이터(data/cards.full.json, public/data/cards.json)와 카드 반영 절차 파일(runs/, direct-adds/)은 건드리지 않는다. 여기 있는 카드 JSON은 게시 전 원고이고, 게시는 별도 PR로 한다.

## 다음에 이어서 할 일

1. 사용자 확인: 카드 형식과 분량, 기존 카드 두 장(2026-07-03_KR_01, 2026-08-25_KR_04) 수정 대기열 여부, 진행 방식.
2. 카드 8장 게시용 PR은 이 기록이 들어간 뒤 따로 연다.
3. 남은 97장 제작. 카드 ID는 정식 11월 회차가 카드를 더하면 바뀔 수 있음.
