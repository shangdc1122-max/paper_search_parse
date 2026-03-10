"""
LLM Provider 抽象基类

定义所有 LLM 服务商客户端必须实现的统一接口。
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, Union
import re
from loguru import logger


class BaseProviderClient(ABC):
    """
    LLM Provider 抽象基类
    
    所有具体的 LLM 服务商客户端（OpenRouter、Gemini、Groq、Ollama等）
    都必须继承此基类并实现其抽象方法。
    
    Attributes:
        provider_name: Provider 名称（如 "openrouter", "gemini"）
        model_name: 使用的模型名称
        api_key: API 认证密钥（本地模型可为 None）
        api_base: API 端点 URL
        timeout: 请求超时时间（秒）
        extra_config: 额外配置参数
    """
    
    def __init__(
        self,
        provider_name: str,
        model_name: str,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        timeout: int = 60,
        extra_config: Optional[Dict[str, Any]] = None
    ):
        """
        初始化 Provider 客户端
        
        Args:
            provider_name: Provider 标识名称
            model_name: 模型名称
            api_key: API 密钥（可选，本地模型无需）
            api_base: API 基础 URL（可选）
            timeout: 请求超时时间，默认 60 秒
            extra_config: 额外的配置参数字典
        """
        self.provider_name = provider_name
        self.model_name = model_name
        self.api_key = api_key
        self.api_base = api_base
        self.timeout = timeout
        self.extra_config = extra_config or {}
        
        # 日志记录初始化信息（脱敏）
        logger.info(
            f"Initializing {self.provider_name} provider | "
            f"model={self.model_name} | "
            f"api_key={self._mask_api_key()} | "
            f"api_base={self.api_base}"
        )
    
    @abstractmethod
    def generate(
        self,
        prompt: str,
        max_tokens: int = 8192,
        temperature: float = 0.2,
        **kwargs
    ) -> str:
        """
        生成文本响应（抽象方法，必须实现）
        
        Args:
            prompt: 输入的提示词
            max_tokens: 最大生成 token 数
            temperature: 温度参数，控制随机性 (0.0-1.0)
            **kwargs: 其他模型特定参数
        
        Returns:
            生成的文本响应
        
        Raises:
            AuthenticationError: 认证失败 (401/403)
            RateLimitError: 触发限流 (429)
            ServerError: 服务器错误 (5xx)
            TimeoutError: 请求超时
            InvalidResponseError: 响应格式错误
        """
        pass
    
    @abstractmethod
    def health_check(self) -> bool:
        """
        健康检查（抽象方法，必须实现）
        
        检查 Provider 服务是否可用，通常通过调用一个简单的测试请求验证。
        
        Returns:
            True 表示服务可用，False 表示不可用
        
        Note:
            此方法应该快速返回（建议 < 5秒），不应执行复杂的推理任务。
        """
        pass
    
    def _mask_api_key(self, key: Optional[str] = None) -> str:
        """
        对 API Key 进行脱敏处理，用于日志记录
        
        Args:
            key: 要脱敏的 API key，默认使用 self.api_key
        
        Returns:
            脱敏后的字符串，格式如 "sk-****abcd" 或 "None"
        
        Examples:
            >>> self.api_key = "sk-1234567890abcdef"
            >>> self._mask_api_key()
            "sk-****cdef"
        """
        target_key = key or self.api_key
        
        if not target_key:
            return "None"
        
        if len(target_key) <= 8:
            # 太短的key完全遮蔽
            return "****"
        
        # 显示前缀和后4位
        prefix = target_key[:3] if target_key.startswith(('sk-', 'gsk_')) else ""
        suffix = target_key[-4:]
        return f"{prefix}****{suffix}"
    
    def _parse_response(
        self,
        response: Union[Dict[str, Any], Any],
        text_keys: list[str] = None
    ) -> str:
        """
        解析不同格式的响应，提取文本内容
        
        支持多种常见的响应格式：
        - OpenAI 格式: {"choices": [{"message": {"content": "..."}}]}
        - 简单格式: {"response": "..."}
        - 对象格式: response.text 或 response.content
        
        Args:
            response: LLM 返回的响应对象或字典
            text_keys: 尝试提取文本的键名列表（优先级从高到低）
        
        Returns:
            提取的文本内容
        
        Raises:
            InvalidResponseError: 无法解析响应格式
        """
        if text_keys is None:
            # 默认的文本键名列表（按优先级）
            text_keys = [
                "content",           # 通用
                "text",              # 通用
                "response",          # Ollama
                "message.content",   # OpenAI style nested
            ]
        
        # 如果是字符串，直接返回
        if isinstance(response, str):
            return response
        
        # 尝试字典键访问
        if isinstance(response, dict):
            # OpenAI 格式特殊处理
            if "choices" in response and len(response["choices"]) > 0:
                choice = response["choices"][0]
                if "message" in choice and "content" in choice["message"]:
                    return choice["message"]["content"]
                if "text" in choice:
                    return choice["text"]
            
            # 尝试常规键名
            for key in text_keys:
                if "." in key:
                    # 处理嵌套键如 "message.content"
                    value = response
                    for subkey in key.split("."):
                        if isinstance(value, dict) and subkey in value:
                            value = value[subkey]
                        else:
                            break
                    if isinstance(value, str):
                        return value
                elif key in response:
                    value = response[key]
                    if isinstance(value, str):
                        return value
        
        # 尝试对象属性访问
        for key in text_keys:
            if hasattr(response, key):
                value = getattr(response, key)
                if isinstance(value, str):
                    return value
        
        # 尝试直接转字符串
        text = str(response)
        if text and text not in ["None", "{}", "[]"]:
            logger.warning(
                f"[{self.provider_name}] Falling back to str() conversion: "
                f"{text[:100]}..."
            )
            return text
        
        # 无法解析
        from ..exceptions import InvalidResponseError
        raise InvalidResponseError(
            provider_name=self.provider_name,
            status_code=None,
            original_error=f"Cannot parse response format: {type(response)}"
        )
    
    def _extract_token_count(
        self,
        response: Union[Dict[str, Any], Any]
    ) -> Dict[str, Optional[int]]:
        """
        从响应中提取 token 使用量信息
        
        Args:
            response: LLM 返回的响应对象或字典
        
        Returns:
            包含 token 统计的字典，格式:
            {
                "prompt_tokens": int or None,
                "completion_tokens": int or None,
                "total_tokens": int or None
            }
        """
        result = {
            "prompt_tokens": None,
            "completion_tokens": None,
            "total_tokens": None
        }
        
        if isinstance(response, dict):
            # OpenAI 格式
            if "usage" in response:
                usage = response["usage"]
                result["prompt_tokens"] = usage.get("prompt_tokens")
                result["completion_tokens"] = usage.get("completion_tokens")
                result["total_tokens"] = usage.get("total_tokens")
            
            # 其他可能的格式
            elif "tokens_used" in response:
                result["total_tokens"] = response["tokens_used"]
        
        # 尝试对象属性
        elif hasattr(response, "usage"):
            usage = response.usage
            if hasattr(usage, "prompt_tokens"):
                result["prompt_tokens"] = usage.prompt_tokens
            if hasattr(usage, "completion_tokens"):
                result["completion_tokens"] = usage.completion_tokens
            if hasattr(usage, "total_tokens"):
                result["total_tokens"] = usage.total_tokens
        
        return result
    
    def __repr__(self) -> str:
        """字符串表示"""
        return (
            f"{self.__class__.__name__}("
            f"provider={self.provider_name}, "
            f"model={self.model_name}, "
            f"api_key={self._mask_api_key()})"
        )
    
    def __str__(self) -> str:
        """用户友好的字符串表示"""
        return f"{self.provider_name}:{self.model_name}"
