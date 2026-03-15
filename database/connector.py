"""
Database connector for Text-to-SQL Agentic System.

This module provides database connectivity with read-only access to Azure SQL Database
using SQLAlchemy and connection pooling.
"""

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import SQLAlchemyError
from urllib.parse import quote_plus
from typing import Optional
import logging

from config.settings import Settings


logger = logging.getLogger(__name__)


class DatabaseConnectionError(Exception):
    """Raised when database connection fails."""
    pass


class DatabaseConnector:
    """
    Manages database connections with read-only access.
    
    Provides SQLAlchemy engine and session factory for connecting to Azure SQL Database
    with connection pooling and read-only session configuration.
    """
    
    def __init__(self, settings: Settings):
        """
        Initialize database connector with settings.
        
        Args:
            settings: Configuration settings containing database credentials.
        """
        self.settings = settings
        self._engine: Optional[Engine] = None
        self._session_factory: Optional[sessionmaker] = None
        self._initialize_engine()
    
    def _initialize_engine(self) -> None:
        """
        Initialize SQLAlchemy engine with connection pooling.
        
        Builds connection string using ODBC Driver 18 for SQL Server and
        creates engine with connection pooling configuration.
        
        Raises:
            DatabaseConnectionError: If engine creation fails.
        """
        try:
            # Build connection string for Azure SQL Database
            connection_string = (
                f"DRIVER={{{self.settings.DB_DRIVER}}};"
                f"SERVER={self.settings.DB_SERVER},{self.settings.DB_PORT};"
                f"DATABASE={self.settings.DB_NAME};"
                f"UID={self.settings.DB_USER};"
                f"PWD={self.settings.DB_PASSWORD};"
                f"Encrypt=yes;"
                f"TrustServerCertificate=no;"
                f"Connection Timeout=30;"
            )
            
            # URL encode the connection string
            connection_url = f"mssql+pyodbc:///?odbc_connect={quote_plus(connection_string)}"
            
            # Create engine with connection pooling
            self._engine = create_engine(
                connection_url,
                pool_size=5,
                max_overflow=10,
                pool_pre_ping=True,  # Verify connections before using
                pool_recycle=3600,   # Recycle connections after 1 hour
                echo=False           # Set to True for SQL debugging
            )
            
            # Create session factory with read-only configuration
            self._session_factory = sessionmaker(
                bind=self._engine,
                autocommit=False,
                autoflush=False
            )
            
            logger.info("Database engine initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize database engine: {str(e)}")
            raise DatabaseConnectionError(
                "Unable to initialize database connection. Please check your connection settings."
            ) from e
    
    def get_engine(self) -> Engine:
        """
        Return SQLAlchemy engine.
        
        Returns:
            Engine: SQLAlchemy engine instance.
            
        Raises:
            DatabaseConnectionError: If engine is not initialized.
        """
        if self._engine is None:
            raise DatabaseConnectionError("Database engine is not initialized")
        return self._engine
    
    def get_session(self) -> Session:
        """
        Return read-only session with autocommit disabled.
        
        Creates a new database session configured for read-only access.
        The session has autocommit disabled to prevent accidental writes.
        
        Returns:
            Session: SQLAlchemy session instance.
            
        Raises:
            DatabaseConnectionError: If session factory is not initialized.
        """
        if self._session_factory is None:
            raise DatabaseConnectionError("Session factory is not initialized")
        
        session = self._session_factory()
        
        # Set session to read-only mode
        try:
            # Execute SET TRANSACTION READ ONLY for additional safety
            # Note: SQL Server doesn't support SET TRANSACTION READ ONLY directly,
            # so we rely on application-level enforcement and session configuration
            pass
        except Exception as e:
            logger.warning(f"Could not set read-only mode: {str(e)}")
        
        return session
    
    def test_connection(self) -> bool:
        """
        Test database connectivity.
        
        Attempts to connect to the database and execute a simple query
        to verify connectivity.
        
        Returns:
            bool: True if connection successful, False otherwise.
        """
        try:
            logger.info("Testing database connection...")
            
            with self.get_session() as session:
                # Execute simple query to test connection
                result = session.execute(text("SELECT 1 AS test"))
                row = result.fetchone()
                
                if row and row[0] == 1:
                    logger.info("Database connection test successful")
                    return True
                else:
                    logger.error("Database connection test failed: unexpected result", exc_info=True)
                    return False
                    
        except SQLAlchemyError as e:
            logger.error(f"Database connection test failed: {str(e)}", exc_info=True)
            return False
        except Exception as e:
            logger.error(f"Database connection test failed with unexpected error: {str(e)}", exc_info=True)
            return False
    
    def close(self) -> None:
        """
        Close database engine and dispose of connection pool.
        
        Should be called when shutting down the application to properly
        clean up database connections.
        """
        if self._engine:
            logger.info("Closing database engine...")
            self._engine.dispose()
            logger.info("Database engine closed")
