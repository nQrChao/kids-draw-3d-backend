"""
儿童绘画转3D打印模型 - 后端服务
使用 FastAPI + TripoSR (Hugging Face) 实现图像转3D
"""

import os
import uuid
import base64
from io import BytesIO
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from services.ai_service import generate_3d_from_image
from services.mesh_service import convert_to_stl, optimize_mesh

# 创建输出目录
OUTPUT_DIR = Path(__file__).parent / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

# 创建 FastAPI 应用
app = FastAPI(
    title="画画变3D API",
    description="将儿童绘画转换为可3D打印的模型",
    version="1.0.0"
)

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 开发环境允许所有来源
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 静态文件服务（用于模型下载）
app.mount("/outputs", StaticFiles(directory=str(OUTPUT_DIR)), name="outputs")


class GenerateRequest(BaseModel):
    """生成请求模型"""
    image: str  # Base64编码的图像数据


class GenerateResponse(BaseModel):
    """生成响应模型"""
    task_id: str
    model_url: str
    stl_url: str
    message: str


@app.get("/")
async def root():
    """健康检查"""
    return {"status": "ok", "message": "画画变3D API 服务运行中 🎨"}


@app.post("/api/generate", response_model=GenerateResponse)
async def generate_3d(request: GenerateRequest):
    """
    接收绘画图像，生成3D模型
    
    Args:
        request: 包含Base64编码图像的请求
        
    Returns:
        包含模型下载URL的响应
    """
    try:
        # 生成唯一任务ID
        task_id = str(uuid.uuid4())[:8]
        
        # 解码Base64图像
        image_data = request.image
        if image_data.startswith('data:image'):
            # 移除Data URL前缀
            image_data = image_data.split(',')[1]
        
        image_bytes = base64.b64decode(image_data)
        
        # 保存原始图像（用于调试）
        image_path = OUTPUT_DIR / f"{task_id}_input.png"
        with open(image_path, "wb") as f:
            f.write(image_bytes)
        
        # 调用AI服务生成3D模型
        model_path = await generate_3d_from_image(
            image_bytes=image_bytes,
            output_dir=OUTPUT_DIR,
            task_id=task_id
        )
        
        # 转换为STL格式（用于3D打印）
        stl_path = await convert_to_stl(
            model_path=model_path,
            output_dir=OUTPUT_DIR,
            task_id=task_id
        )
        
        # 优化模型（确保可打印）
        await optimize_mesh(stl_path)
        
        # 返回下载URL
        model_url = f"/outputs/{model_path.name}"
        stl_url = f"/outputs/{stl_path.name}"
        
        return GenerateResponse(
            task_id=task_id,
            model_url=model_url,
            stl_url=stl_url,
            message="3D模型生成成功！✨"
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"生成失败: {str(e)}"
        )


@app.get("/api/download/{task_id}")
async def download_stl(task_id: str):
    """
    下载STL文件
    
    Args:
        task_id: 任务ID
        
    Returns:
        STL文件
    """
    stl_path = OUTPUT_DIR / f"{task_id}_model.stl"
    
    if not stl_path.exists():
        raise HTTPException(
            status_code=404,
            detail="模型文件不存在"
        )
    
    return FileResponse(
        path=stl_path,
        filename=f"my-3d-model-{task_id}.stl",
        media_type="application/octet-stream"
    )


@app.get("/api/status/{task_id}")
async def get_status(task_id: str):
    """
    查询任务状态
    
    Args:
        task_id: 任务ID
        
    Returns:
        任务状态
    """
    model_path = OUTPUT_DIR / f"{task_id}_model.glb"
    stl_path = OUTPUT_DIR / f"{task_id}_model.stl"
    
    if stl_path.exists():
        return {"status": "completed", "message": "模型已生成"}
    elif model_path.exists():
        return {"status": "processing", "message": "正在转换格式..."}
    else:
        return {"status": "pending", "message": "等待处理..."}


if __name__ == "__main__":
    import uvicorn
    print("🚀 启动 画画变3D API 服务...")
    print("📡 API文档: http://localhost:8000/docs")
    uvicorn.run(app, host="0.0.0.0", port=8000)
