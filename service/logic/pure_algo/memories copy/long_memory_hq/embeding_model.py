from sentence_transformers import SentenceTransformer
import os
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