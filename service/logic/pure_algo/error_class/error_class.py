
class NetworkError(Exception):
    """网络异常基类"""
    pass

class DatabaseNetworkError(NetworkError):
    """网络质量差异常"""
    
    def __init__(self, message="网络连接质量差", latency_ms=None, packet_loss=None, url=None):
        self.message = message
        self.latency_ms = latency_ms  # 延迟（毫秒）
        self.packet_loss = packet_loss  # 丢包率
        self.url = url  # 发生问题的URL
        super().__init__(self.message)
    
    def __str__(self):
        details = []
        if self.latency_ms:
            details.append(f"延迟: {self.latency_ms}ms")
        if self.packet_loss:
            details.append(f"丢包率: {self.packet_loss}%")
        if self.url:
            details.append(f"URL: {self.url}")
        
        if details:
            return f"{self.message} ({'; '.join(details)})"
        return self.message

# # 使用示例
# def test_network_connection():
#     # 模拟网络检测
#     latency = 5000  # 5秒延迟
#     packet_loss = 30  # 30%丢包率
    
#     if latency > 1000:  # 延迟超过1秒
#         raise DatabaseNetworkError(
#             message="网络延迟过高"
#         )
#     return "网络正常"

# # 外层捕获
# try:
#     result = test_network_connection()
# except DatabaseNetworkError as e:
#     print(f"捕获到网络差异常: {e}")
#     # print(f"延迟: {e.latency_ms}ms")
#     # print(f"丢包率: {e.packet_loss}%")
#     # print(f"问题URL: {e.url}")
#     # 可以在这里进行重试、切换网络等处理
# except NetworkError as e:
#     print(f"捕获到其他网络异常: {e}")
# except Exception as e:
#     print(f"捕获到其他异常: {e}")