from sentence_transformers import SentenceTransformer
import os
import asyncio
from concurrent.futures import ThreadPoolExecutor

class TextEmbedder:
    def __init__(self, model_path='all-MiniLM-L6-v2'):
        """
        初始化文本嵌入器

        Args:
            model_path (str): 模型名称或本地模型路径
        """
        # 检查是否为本地路径
        if os.path.exists(model_path):
            # 从本地路径加载模型
            self.model = SentenceTransformer(model_path)
            #print(f"从本地路径加载模型: {model_path}")
        else:
            # 从预训练模型名称加载（会自动下载）
            self.model = SentenceTransformer(model_path)
            #print(f"加载预训练模型: {model_path}")
        self._executor = ThreadPoolExecutor(max_workers=2)
        self._semaphore = None

    def _get_semaphore(self):
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(2)
        return self._semaphore

    def embed_text(self, text):
        """
        将文本转换为嵌入向量

        Args:
            text (str or list): 单个文本或文本列表

        Returns:
            numpy.ndarray: 嵌入向量
        """
        if isinstance(text, str):
            text = [text]
        embeddings = self.model.encode(text)
        return embeddings

    async def async_embed_text(self, text):
        """
        异步版本的文本嵌入，通过线程池执行 encode，不阻塞事件循环。
        同时用 Semaphore 限制最大并发数为 2。
        """
        loop = asyncio.get_event_loop()
        async with self._get_semaphore():
            return await loop.run_in_executor(self._executor, self.embed_text, text)