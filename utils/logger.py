"""
Logging utility module for the Text-to-SQL agentic system.

This module provides centralized logging configuration with sensitive data protection.
Implements Requirements 13.1, 13.2, 13.4.
"""

import logging
import re
from typing import Optional


def sanitize_log_message(message: str) -> str:
    """
    Remove sensitive information from log messages.
    
    Redacts patterns matching passwords, API keys, tokens, and other sensitive data.
    Replaces sensitive data with "[REDACTED]" placeholder.
    
    Args:
        message: The log message to sanitize
        
    Returns:
        Sanitized message with sensitive data redacted
        
    Validates: Requirements 2.5, 13.4
    """
    if not message:
        return message
    
    # Patterns to redact
    patterns = [
        # API keys (various formats)
        (r'api[_-]?key["\s:=]+["\']?([a-zA-Z0-9_\-]{20,})["\']?', r'api_key="[REDACTED]"'),
        (r'AZURE_OPENAI_API_KEY["\s:=]+["\']?([a-zA-Z0-9_\-]{20,})["\']?', r'AZURE_OPENAI_API_KEY="[REDACTED]"'),
        
        # Passwords (various formats)
        (r'password["\s:=]+["\']?([^"\s,;]+)["\']?', r'password="[REDACTED]"'),
        (r'Password["\s:=]+["\']?([^"\s,;]+)["\']?', r'Password="[REDACTED]"'),
        (r'PASSWORD["\s:=]+["\']?([^"\s,;]+)["\']?', r'PASSWORD="[REDACTED]"'),
        (r'pwd["\s:=]+["\']?([^"\s,;]+)["\']?', r'pwd="[REDACTED]"'),
        
        # Connection strings with passwords
        (r'(Password=)([^;]+)', r'\1[REDACTED]'),
        (r'(PWD=)([^;]+)', r'\1[REDACTED]'),
        
        # Bearer tokens
        (r'Bearer\s+([a-zA-Z0-9_\-\.]+)', r'Bearer [REDACTED]'),
        
        # Authorization headers
        (r'Authorization["\s:=]+["\']?([^"\s,;]+)["\']?', r'Authorization="[REDACTED]"'),
        
        # Generic secrets
        (r'secret["\s:=]+["\']?([^"\s,;]+)["\']?', r'secret="[REDACTED]"'),
        (r'token["\s:=]+["\']?([^"\s,;]+)["\']?', r'token="[REDACTED]"'),
    ]
    
    sanitized = message
    for pattern, replacement in patterns:
        sanitized = re.sub(pattern, replacement, sanitized, flags=re.IGNORECASE)
    
    return sanitized


def setup_logger(name: str, level: Optional[int] = None) -> logging.Logger:
    """
    Create and configure a logger instance.
    
    Configures logging format: "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    Sets default log level to INFO.
    
    Args:
        name: Name for the logger (typically __name__ of the calling module)
        level: Optional logging level (defaults to INFO)
        
    Returns:
        Configured logger instance
        
    Validates: Requirements 13.1, 13.2
    """
    # Create logger
    logger = logging.getLogger(name)
    
    # Set level (default to INFO)
    if level is None:
        level = logging.INFO
    logger.setLevel(level)
    
    # Avoid adding duplicate handlers if logger already configured
    if logger.handlers:
        return logger
    
    # Create console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    
    # Create formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    console_handler.setFormatter(formatter)
    
    # Add handler to logger
    logger.addHandler(console_handler)
    
    return logger
