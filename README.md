# 昱成報告書產生系統

Flask + WeasyPrint 報告書產生器。客戶資料只需填寫一次綜合版表單，即可分別建立：

- 自然人財務規劃報告書 PDF
- 法人財務顧問報告書 PDF

綜合版表單位於 `/綜合版`；原本的 `/自然人` 與 `/法人` 會自動轉到綜合版，避免使用兩套表單重複輸入。

## 存取方式

服務預設拒絕所有未授權請求。部署時必須設定：

- `APP_ACCESS_TOKEN`：至少 32 bytes 的隨機權杖
- `SECRET_KEY`：Flask session 簽章金鑰
- `SESSION_COOKIE_SECURE=true`：正式 HTTPS 環境啟用

客戶第一次使用以下格式的秘密連結：

```text
https://<deployment-host>/?access=<APP_ACCESS_TOKEN>
```

驗證成功後，權杖會從網址列移除，並由 HttpOnly session cookie 維持授權。

## 本機執行

```bash
docker build -t yucheng-report .
docker run --rm -p 8080:8080 \
  -e APP_ACCESS_TOKEN=replace-with-a-long-random-token \
  -e SECRET_KEY=replace-with-another-long-random-value \
  yucheng-report
```

健康檢查：`GET /healthz`

正式環境使用單一 Gunicorn worker 搭配兩個 threads，確保產生 PDF 時健康檢查仍可回應，同時控制免費方案的記憶體用量。
