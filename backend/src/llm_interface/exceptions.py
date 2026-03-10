"""
LLM Provider 统一异常类

定义所有LLM服务商客户端使用的标准化异常体系，便于统一错误处理。
"""

from typing import Optional, Any


class LLMProviderError(Exception):
    """
    LLM Provider 异常基类
    
    所有LLM provider相关的异常都继承自此基类。
    
    Attributes:
        provider_name: 发生错误的provider名称
        status_code: HTTP状态码（如果适用）
        original_error: 原始异常对象或错误信息
        message: 人类可读的错误描述
    """
    
    def __init__(
        self,
        message: str,
        provider_name: Optional[str] = None,
        status_code: Optional[int] = None,
        original_error: Optional[Any] = None
    ):
        """
        初始化异常
        
        Args:
            message: 错误描述信息
            provider_name: Provider名称
            status_code: HTTP状态码
            original_error: 原始异常或错误详情
        """
        self.message = message
        self.provider_name = provider_name
        self.status_code = status_code
        self.original_error = original_error
        super().__init__(self.message)
    
    def __str__(self) -> str:
        """返回详细的错误信息"""
        parts = [self.message]
        
        if self.provider_name:
            parts.append(f"Provider: {self.provider_name}")
        
        if self.status_code:
            parts.append(f"Status: {self.status_code}")
        
        if self.original_error:
            parts.append(f"Original: {self.original_error}")
        
        return " | ".join(parts)
    
    def __repr__(self) -> str:
        """返回异常的技术表示"""
        return (
            f"{self.__class__.__name__}("
            f"message={self.message!r}, "
            f"provider={self.provider_name!r}, "
            f"status={self.status_code})"
        )


class AuthenticationError(LLMProviderError):
    """
    认证错误 (HTTP 401/403)
    
    当API key无效、过期或权限不足时抛出。
    通常需要立即切换到下一个provider，不应重试。
    """
    
    def __init__(
        self,
        provider_name: Optional[str] = None,
        status_code: Optional[int] = None,
        original_error: Optional[Any] = None
    ):
        message = "Authentication failed - invalid or missing API key"
        super().__init__(
            message=message,
            provider_name=provider_name,
            status_code=status_code,
            original_error=original_error
        )


class RateLimitError(LLMProviderError):
    """
    限流错误 (HTTP 429)
    
    当请求频率超过provider限制时抛出。
    应该使用指数退避策略重试，或切换到其他provider。
    
    Attributes:
        retry_after: 建议的重试等待时间（秒）
    """
    
    def __init__(
        self,
        provider_name: Optional[str] = None,
        status_code: int = 429,
        original_error: Optional[Any] = None,
        retry_after: Optional[int] = None
    ):
        message = "Rate limit exceeded - too many requests"
        if retry_after:
            message += f" (retry after {retry_after}s)"
        
        super().__init__(
            message=message,
            provider_name=provider_name,
            status_code=status_code,
            original_error=original_error
        )
        self.retry_after = retry_after


class ServerError(LLMProviderError):
    """
    服务器错误 (HTTP 5xx)
    
    当provider服务端出现内部错误时抛出。
    通常可以重试，如果持续失败则切换provider。
    """
    
    def __init__(
        self,
        provider_name: Optional[str] = None,
        status_code: Optional[int] = None,
        original_error: Optional[Any] = None
    ):
        message = "Server error - provider internal failure"
        super().__init__(
            message=message,
            provider_name=provider_name,
            status_code=status_code,
            original_error=original_error
        )


class TimeoutError(LLMProviderError):
    """
    超时错误
    
    当请求超过设定的超时时间时抛出。
    可以重试，但应考虑降低并发或切换provider。
    """
    
    def __init__(
        self,
        provider_name: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
        original_error: Optional[Any] = None
    ):
        message = "Request timeout"
        if timeout_seconds:
            message += f" (after {timeout_seconds}s)"
        
        super().__init__(
            message=message,
            provider_name=provider_name,
            status_code=None,
            original_error=original_error
        )
        self.timeout_seconds = timeout_seconds


class InvalidResponseError(LLMProviderError):
    """
    响应格式错误
    
    当provider返回的响应无法解析或格式不符合预期时抛出。
    通常表示API变更或网络数据损坏，应记录详细日志并切换provider。
    """
    
    def __init__(
        self,
        provider_name: Optional[str] = None,
        status_code: Optional[int] = None,
        original_error: Optional[Any] = None
    ):
        message = "Invalid response format - cannot parse provider output"
        super().__init__(
            message=message,
            provider_name=provider_name,
            status_code=status_code,
            original_error=original_error
        )


class ProviderUnavailableError(LLMProviderError):
    """
    服务不可用
    
    当provider服务完全不可达时抛出（如网络断开、DNS解析失败）。
    应立即切换到其他provider，不建议重试。
    """
    
    def __init__(
        self,
        provider_name: Optional[str] = None,
        original_error: Optional[Any] = None
    ):
        message = "Provider service unavailable - cannot reach endpoint"
        super().__init__(
            message=message,
            provider_name=provider_name,
            status_code=None,
            original_error=original_error
        )


class ModelNotFoundError(LLMProviderError):
    """
    模型不存在
    
    当请求的模型在provider中不存在或不可用时抛出。
    通常需要检查配置文件中的模型名称是否正确。
    """
    
    def __init__(
        self,
        model_name: str,
        provider_name: Optional[str] = None,
        status_code: Optional[int] = None,
        original_error: Optional[Any] = None
    ):
        message = f"Model '{model_name}' not found or unavailable"
        super().__init__(
            message=message,
            provider_name=provider_name,
            status_code=status_code,
            original_error=original_error
        )
        self.model_name = model_name


# 异常映射：HTTP状态码到异常类
HTTP_STATUS_TO_EXCEPTION = {
    401: AuthenticationError,
    403: AuthenticationError,
    429: RateLimitError,
    500: ServerError,
    502: ServerError,
    503: ServerError,
    504: ServerError,
}


def map_http_error(
    status_code: int,
    provider_name: Optional[str] = None,
    response_text: Optional[str] = None
) -> LLMProviderError:
    """
    将HTTP状态码映射到对应的异常类
    
    Args:
        status_code: HTTP状态码
        provider_name: Provider名称
        response_text: 响应文本（用于详细错误信息）
    
    Returns:
        对应的异常实例
    """
    exception_class = HTTP_STATUS_TO_EXCEPTION.get(
        status_code,
        LLMProviderError
    )
    
    return exception_class(
        provider_name=provider_name,
        status_code=status_code,
        original_error=response_text
    )
