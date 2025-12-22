"""
YouTube to Google Drive API
使用 FastAPI + yt-dlp + Google Drive API

作者: Claude AI
版本: 1.0.0
日期: 2024-12-21
"""

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import yt_dlp
import os
import tempfile
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
import uvicorn
from datetime import datetime
import logging

# 設定日誌
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 建立 FastAPI 應用程式
app = FastAPI(
    title="YouTube to Google Drive API",
    description="下載 YouTube 影片並直接上傳到 Google Drive",
    version="1.0.0"
)

# CORS 設定 - 允許 GAS 呼叫
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生產環境建議限制為你的 GAS 網址
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==================== 資料模型 ====================

class VideoInfoRequest(BaseModel):
    """影片資訊請求"""
    video_url: str

class DownloadRequest(BaseModel):
    """下載請求"""
    video_url: str
    format_type: str = "mp4"  # mp4 or mp3
    access_token: str  # Google Drive OAuth token
    folder_id: Optional[str] = None  # Drive 資料夾 ID（選用）

class VideoInfoResponse(BaseModel):
    """影片資訊回應"""
    success: bool
    video_id: str
    title: str
    duration: int
    uploader: str
    thumbnail: str
    view_count: int
    
class DownloadResponse(BaseModel):
    """下載回應"""
    success: bool
    message: str
    file_id: Optional[str] = None
    file_name: Optional[str] = None
    file_url: Optional[str] = None

# ==================== 核心功能 ====================

def get_video_info(url: str) -> dict:
    """
    取得 YouTube 影片資訊
    
    Args:
        url: YouTube 影片網址
        
    Returns:
        dict: 影片資訊
        
    Raises:
        Exception: 取得失敗時
    """
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'extract_flat': False,
        # 反反爬蟲設定 - 強化版
        'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'extractor_args': {
            'youtube': {
                'player_client': ['ios', 'android', 'web'],
                'player_skip': ['webpage', 'configs'],
                'skip': ['hls', 'dash']
            }
        },
        # 額外設定
        'nocheckcertificate': True,
        'source_address': '0.0.0.0',
    }
    
    try:
        logger.info(f"正在取得影片資訊: {url}")
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            
            result = {
                'success': True,
                'video_id': info.get('id'),
                'title': info.get('title'),
                'duration': info.get('duration', 0),
                'uploader': info.get('uploader', 'Unknown'),
                'thumbnail': info.get('thumbnail', ''),
                'view_count': info.get('view_count', 0),
            }
            
            logger.info(f"成功取得影片資訊: {result['title']}")
            return result
            
    except Exception as e:
        logger.error(f"取得影片資訊失敗: {str(e)}")
        raise Exception(f"無法取得影片資訊: {str(e)}")


def download_video(url: str, format_type: str = "mp4") -> tuple:
    """
    下載 YouTube 影片到暫存檔
    
    Args:
        url: YouTube 影片網址
        format_type: 下載格式 (mp4 或 mp3)
        
    Returns:
        tuple: (檔案路徑, 檔案名稱)
        
    Raises:
        Exception: 下載失敗時
    """
    # 建立暫存目錄
    temp_dir = tempfile.mkdtemp()
    logger.info(f"建立暫存目錄: {temp_dir}")
    
    # 通用的反反爬蟲設定 - 強化版
    common_opts = {
        'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'extractor_args': {
            'youtube': {
                'player_client': ['ios', 'android', 'web'],
                'player_skip': ['webpage', 'configs'],
                'skip': ['hls', 'dash']
            }
        },
        'nocheckcertificate': True,
        'source_address': '0.0.0.0',
        # 重試設定
        'retries': 10,
        'fragment_retries': 10,
    }
    
    # 設定下載選項
    if format_type == "mp3":
        ydl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': os.path.join(temp_dir, '%(title)s.%(ext)s'),
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'keepvideo': False,
            **common_opts,  # 加入反反爬蟲設定
        }
    else:  # mp4
        ydl_opts = {
            'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
            'outtmpl': os.path.join(temp_dir, '%(title)s.%(ext)s'),
            'merge_output_format': 'mp4',
            **common_opts,  # 加入反反爬蟲設定
        }
    
    try:
        logger.info(f"開始下載: {url} (格式: {format_type})")
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            
            # 找出實際下載的檔案
            if format_type == "mp3":
                filename = f"{info['title']}.mp3"
            else:
                filename = f"{info['title']}.mp4"
            
            filepath = os.path.join(temp_dir, filename)
            
            # 檢查檔案是否存在，若不存在則找第一個檔案
            if not os.path.exists(filepath):
                files = os.listdir(temp_dir)
                if files:
                    filepath = os.path.join(temp_dir, files[0])
                    filename = files[0]
            
            logger.info(f"下載完成: {filename}")
            return filepath, filename
            
    except Exception as e:
        # 清理暫存目錄
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
        logger.error(f"下載失敗: {str(e)}")
        raise Exception(f"下載失敗: {str(e)}")


def upload_to_drive(filepath: str, filename: str, access_token: str, folder_id: Optional[str] = None) -> dict:
    """
    上傳檔案到 Google Drive
    
    Args:
        filepath: 檔案路徑
        filename: 檔案名稱
        access_token: Google Drive OAuth token
        folder_id: Drive 資料夾 ID（選用）
        
    Returns:
        dict: 上傳結果
        
    Raises:
        Exception: 上傳失敗時
    """
    try:
        logger.info(f"開始上傳到 Drive: {filename}")
        
        # 建立 credentials
        creds = Credentials(token=access_token)
        
        # 建立 Drive API service
        service = build('drive', 'v3', credentials=creds)
        
        # 檔案 metadata
        file_metadata = {
            'name': filename
        }
        
        # 如果指定資料夾
        if folder_id:
            file_metadata['parents'] = [folder_id]
        
        # 上傳檔案
        media = MediaFileUpload(
            filepath,
            resumable=True,
            chunksize=10*1024*1024  # 10 MB chunks
        )
        
        file = service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id, name, webViewLink, size'
        ).execute()
        
        logger.info(f"上傳完成: {file.get('name')} (ID: {file.get('id')})")
        
        return {
            'success': True,
            'file_id': file.get('id'),
            'file_name': file.get('name'),
            'file_url': file.get('webViewLink'),
            'file_size': file.get('size')
        }
        
    except Exception as e:
        logger.error(f"上傳到 Drive 失敗: {str(e)}")
        raise Exception(f"上傳到 Drive 失敗: {str(e)}")


def cleanup_file(filepath: str):
    """
    清理下載的暫存檔
    
    Args:
        filepath: 檔案路徑
    """
    try:
        import shutil
        temp_dir = os.path.dirname(filepath)
        shutil.rmtree(temp_dir, ignore_errors=True)
        logger.info(f"已清理暫存目錄: {temp_dir}")
    except Exception as e:
        logger.warning(f"清理暫存檔失敗: {str(e)}")

# ==================== API 端點 ====================

@app.get("/")
async def root():
    """
    API 首頁
    """
    return {
        "name": "YouTube to Google Drive API",
        "version": "1.0.0",
        "description": "下載 YouTube 影片並直接上傳到 Google Drive",
        "endpoints": {
            "GET /": "API 資訊",
            "GET /health": "健康檢查",
            "POST /api/video-info": "取得影片資訊",
            "POST /api/download-to-drive": "下載並上傳到 Google Drive"
        },
        "documentation": "/docs",
        "timestamp": datetime.now().isoformat()
    }


@app.get("/health")
async def health_check():
    """
    健康檢查端點
    """
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat()
    }


@app.post("/api/video-info", response_model=VideoInfoResponse)
async def get_info(request: VideoInfoRequest):
    """
    取得 YouTube 影片詳細資訊
    
    Args:
        request: 包含 video_url 的請求
        
    Returns:
        VideoInfoResponse: 影片資訊
    """
    try:
        info = get_video_info(request.video_url)
        return info
    except Exception as e:
        logger.error(f"API 錯誤 - 取得影片資訊: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/download-to-drive", response_model=DownloadResponse)
async def download_to_drive_endpoint(request: DownloadRequest, background_tasks: BackgroundTasks):
    """
    下載 YouTube 影片並上傳到 Google Drive
    
    Args:
        request: 包含 video_url, format_type, access_token 的請求
        background_tasks: FastAPI 背景任務
        
    Returns:
        DownloadResponse: 下載結果
    """
    filepath = None
    
    try:
        # 1. 下載影片
        logger.info(f"開始處理下載請求: {request.video_url}")
        filepath, filename = download_video(request.video_url, request.format_type)
        
        # 2. 上傳到 Google Drive
        upload_result = upload_to_drive(
            filepath, 
            filename, 
            request.access_token,
            request.folder_id
        )
        
        # 3. 在背景清理暫存檔
        background_tasks.add_task(cleanup_file, filepath)
        
        logger.info(f"請求處理完成: {filename}")
        
        return DownloadResponse(
            success=True,
            message="下載並上傳成功",
            file_id=upload_result['file_id'],
            file_name=upload_result['file_name'],
            file_url=upload_result['file_url']
        )
        
    except Exception as e:
        # 清理可能存在的暫存檔
        if filepath:
            try:
                cleanup_file(filepath)
            except:
                pass
        
        logger.error(f"API 錯誤 - 下載並上傳: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# ==================== 啟動設定 ====================

if __name__ == "__main__":
    # 取得連接埠（Render 會設定 PORT 環境變數）
    port = int(os.environ.get("PORT", 8000))
    
    # 啟動服務
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        log_level="info"
    )
