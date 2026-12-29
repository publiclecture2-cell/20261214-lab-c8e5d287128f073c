# Nyangsroom 카드뉴스 관리자
- 미리보기: 기존 `source-watch/start.sh`를 쓰고 `/admin`에서 로그인한다.
- 배포 빌드: `bash prepare-assets.sh`로 공개 기사 스냅샷과 편집기 정적 파일을 준비한다.
- D1 초기화: `wrangler d1 execute nyangsroom-cards-room29 --remote --file schema.sql`.
- Cloudflare의 `ADMIN_PASSWORD`는 비밀 값으로 설정한다. 실습실 미리보기 값은 로컬 `source-watch/.studio-private/admin-password.txt`에만 둔다.
- 배포: `wrangler deploy --name moondo-20261214-room-29`.
- 개인 편집 데이터, 비밀번호, SQLite 파일, R2 자료는 Git에 저장하지 않는다. 로컬 편집본과 공개 Worker 편집본은 별개다.
