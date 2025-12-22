# 使用 Python 3.11 精簡版作為基礎映像
FROM python:3.11-slim

# 設定工作目錄
WORKDIR /app

# 安裝系統相依套件
# FFmpeg: yt-dlp 需要用來處理影片/音訊
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    ffmpeg \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# 複製 requirements.txt
COPY requirements.txt .

# 安裝 Python 套件
RUN pip install --no-cache-dir -r requirements.txt

# 複製應用程式檔案
COPY main.py .

# 暴露連接埠
# Render 會自動設定 PORT 環境變數
EXPOSE 8000

# 啟動命令
# 使用 uvicorn 啟動 FastAPI 應用程式
CMD uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
