"""
Configuration management for Text-to-SQL Agentic System.

This module provides centralized configuration loading from environment variables
and validation of required settings.
"""

import os
from dataclasses import dataclass
from typing import Optional
from dotenv import load_dotenv


class ConfigurationError(Exception):
    """Raised when required configuration is missing or invalid."""
    pass


@dataclass
class Settings:
    """
    System configuration loaded from environment variables.
    
    Loads configuration using python-dotenv and provides validation
    for required settings. All Azure OpenAI and database constants
    are defined here.
    """
    
    # Azure OpenAI Configuration
    AZURE_OPENAI_API_KEY: str
    AZURE_OPENAI_ENDPOINT: str = "https://your-resource.openai.azure.com/"
    AZURE_OPENAI_API_VERSION: str = "2024-12-01-preview"
    AZURE_OPENAI_DEPLOYMENT: str = "your-deployment-name"
    AZURE_OPENAI_MODEL: str = "gpt-4o-mini"
    
    # Embedding Configuration
    AZURE_EMBEDDING_API_VERSION: str = "2023-05-15"
    AZURE_EMBEDDING_DEPLOYMENT: str = "your-embedding-deployment"
    
    # Database Configuration
    DB_SERVER: str = "your-server.database.windows.net"
    DB_NAME: str = "your-database"
    DB_USER: str = "your-username"
    DB_PASSWORD: str = "your-password"
    DB_PORT: int = 1433
    DB_DRIVER: str = "ODBC Driver 17 for SQL Server"
    
    # System Configuration
    MAX_DB_ROWS: int = 500
    MAX_ANSWER_ROWS: int = 50
    TOP_K_TABLES: int = 3
    LLM_TEMPERATURE: float = 0.0
    
    def validate(self) -> None:
        """
        Validate that all required configuration is present.
        
        Raises:
            ConfigurationError: If AZURE_OPENAI_API_KEY is missing or empty.
        """
        if not self.AZURE_OPENAI_API_KEY or self.AZURE_OPENAI_API_KEY.strip() == "":
            raise ConfigurationError(
                "Configuration error: AZURE_OPENAI_API_KEY environment variable is required "
                "but not set. Please add it to your .env file."
            )
    
    @classmethod
    def from_env(cls) -> "Settings":
        """
        Load settings from environment variables.
        
        Loads .env file if present and creates Settings instance with
        values from environment variables, using defaults where not specified.
        
        Returns:
            Settings: Configured settings instance.
        """
        # Load environment variables from .env file
        load_dotenv()
        
        # Load configuration with environment variables, using defaults where not specified
        settings = cls(
            # Required
            AZURE_OPENAI_API_KEY=os.getenv("AZURE_OPENAI_API_KEY", ""),
            
            # Azure OpenAI - optional overrides
            AZURE_OPENAI_ENDPOINT=os.getenv(
                "AZURE_OPENAI_ENDPOINT", 
                "https://your-resource.openai.azure.com/"
            ),
            AZURE_OPENAI_API_VERSION=os.getenv(
                "AZURE_OPENAI_API_VERSION", 
                "2024-12-01-preview"
            ),
            AZURE_OPENAI_DEPLOYMENT=os.getenv("AZURE_OPENAI_DEPLOYMENT", "your-deployment-name"),
            AZURE_OPENAI_MODEL=os.getenv("AZURE_OPENAI_MODEL", "gpt-4o-mini"),
            
            # Embedding - optional overrides
            AZURE_EMBEDDING_API_VERSION=os.getenv(
                "AZURE_EMBEDDING_API_VERSION", 
                "2023-05-15"
            ),
            AZURE_EMBEDDING_DEPLOYMENT=os.getenv(
                "AZURE_EMBEDDING_DEPLOYMENT", 
                "your-embedding-deployment"
            ),
            
            # Database - optional overrides
            DB_SERVER=os.getenv("DB_SERVER", "your-server.database.windows.net"),
            DB_NAME=os.getenv("DB_NAME", "your-database"),
            DB_USER=os.getenv("DB_USER", "your-username"),
            DB_PASSWORD=os.getenv("DB_PASSWORD", "your-password"),
            DB_PORT=int(os.getenv("DB_PORT", "1433")),
            DB_DRIVER=os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server"),
            
            # System constants - not overridable
            MAX_DB_ROWS=500,
            MAX_ANSWER_ROWS=50,
            TOP_K_TABLES=3,
            LLM_TEMPERATURE=0.0,
        )
        
        return settings


def load_settings() -> Settings:
    """
    Load and validate settings from environment.
    
    Convenience function that loads settings from environment variables
    and validates required configuration.
    
    Returns:
        Settings: Validated settings instance.
        
    Raises:
        ConfigurationError: If required configuration is missing.
    """
    settings = Settings.from_env()
    settings.validate()
    return settings
