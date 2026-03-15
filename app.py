"""
Text-to-SQL Agentic System - Streamlit Application

This is the main entry point for the Text-to-SQL agentic system. It provides
a web interface for users to submit natural language queries and view results.

The application initializes all system components at startup including:
- Configuration settings
- Database connector
- Schema extractor and indexer
- All agents (Query Understanding, SQL Generator, SQL Validator, Answer)
- Database plugin
- Pipeline orchestrator

Validates: Requirements 11.1, 12.1, 14.1, 14.2, 15.5
"""

import streamlit as st
from openai import AzureOpenAI
import logging

from config.settings import Settings, ConfigurationError, load_settings
from database.connector import DatabaseConnector, DatabaseConnectionError
from database.schema_extractor import SchemaExtractor, SchemaExtractionError
from schema_index.schema_indexer import SchemaIndexer, EmbeddingError
from agents.query_understanding_agent import QueryUnderstandingAgent
from agents.sql_generator_agent import SQLGeneratorAgent
from agents.sql_validator_agent import SQLValidatorAgent
from agents.answer_agent import AnswerAgent
from plugins.db_plugin import DatabasePlugin
from orchestrator.pipeline import PipelineOrchestrator
from utils.logger import setup_logger


# Set up logging
logger = setup_logger(__name__)


def initialize_system():
    """
    Initialize all system components at startup.
    
    Creates and initializes:
    - Settings from environment variables
    - Azure OpenAI clients (LLM and embedding)
    - Database connector
    - Schema extractor
    - Schema indexer with FAISS index
    - All agents (Query Understanding, SQL Generator, SQL Validator, Answer)
    - Database plugin
    - Pipeline orchestrator
    
    Returns:
        tuple: (PipelineOrchestrator, dict of schemas, Settings) if successful
        
    Raises:
        ConfigurationError: If required configuration is missing
        DatabaseConnectionError: If database connection fails
        SchemaExtractionError: If schema extraction fails
        EmbeddingError: If schema embedding fails
        
    Validates: Requirements 11.1, 12.1, 14.1, 14.2, 15.5
    """
    try:
        logger.info("Initializing Text-to-SQL system...")
        
        # Step 1: Load and validate settings
        logger.info("Loading configuration settings...")
        settings = load_settings()
        logger.info("Configuration loaded successfully")
        
        # Step 2: Initialize Azure OpenAI clients
        logger.info("Initializing Azure OpenAI clients...")
        
        # LLM client for agents
        llm_client = AzureOpenAI(
            api_key=settings.AZURE_OPENAI_API_KEY,
            api_version=settings.AZURE_OPENAI_API_VERSION,
            azure_endpoint=settings.AZURE_OPENAI_ENDPOINT
        )
        
        # Embedding client for schema indexing
        embedding_client = AzureOpenAI(
            api_key=settings.AZURE_OPENAI_API_KEY,
            api_version=settings.AZURE_EMBEDDING_API_VERSION,
            azure_endpoint=settings.AZURE_OPENAI_ENDPOINT
        )
        
        logger.info("Azure OpenAI clients initialized successfully")
        
        # Step 3: Initialize database connector
        logger.info("Initializing database connector...")
        db_connector = DatabaseConnector(settings)
        
        # Test database connection
        if not db_connector.test_connection():
            raise DatabaseConnectionError("Database connection test failed")
        
        logger.info("Database connector initialized successfully")
        
        # Step 4: Extract database schema
        logger.info("Extracting database schema...")
        schema_extractor = SchemaExtractor(db_connector)
        schemas = schema_extractor.extract_schema()
        logger.info(f"Schema extraction complete: {len(schemas)} tables extracted")
        
        # Step 5: Build FAISS index for schema search
        logger.info("Building FAISS index for schema embeddings...")
        schema_indexer = SchemaIndexer(embedding_client, settings)
        schema_indexer.build_index(schemas, schema_extractor, db_connector)
        logger.info("FAISS index built successfully")
        
        # Step 6: Initialize agents
        logger.info("Initializing agents...")
        
        query_agent = QueryUnderstandingAgent(llm_client, settings)
        sql_agent = SQLGeneratorAgent(llm_client, settings)
        validator_agent = SQLValidatorAgent(llm_client, settings)
        answer_agent = AnswerAgent(llm_client, settings)
        
        logger.info("All agents initialized successfully")
        
        # Step 7: Initialize database plugin
        logger.info("Initializing database plugin...")
        db_plugin = DatabasePlugin(db_connector, settings)
        logger.info("Database plugin initialized successfully")
        
        # Step 8: Initialize pipeline orchestrator
        logger.info("Initializing pipeline orchestrator...")
        orchestrator = PipelineOrchestrator(
            schema_indexer=schema_indexer,
            query_agent=query_agent,
            sql_agent=sql_agent,
            validator_agent=validator_agent,
            db_plugin=db_plugin,
            answer_agent=answer_agent
        )
        logger.info("Pipeline orchestrator initialized successfully")
        
        logger.info("System initialization complete!")
        
        return orchestrator, schemas, settings
        
    except ConfigurationError as e:
        error_msg = f"Configuration error: {str(e)}"
        logger.error(error_msg)
        st.error(error_msg)
        st.stop()
        
    except DatabaseConnectionError as e:
        error_msg = f"Database connection error: {str(e)}"
        logger.error(error_msg)
        st.error(error_msg)
        st.info("Please check your database connection settings and try again.")
        st.stop()
        
    except SchemaExtractionError as e:
        error_msg = f"Schema extraction error: {str(e)}"
        logger.error(error_msg)
        st.error(error_msg)
        st.info("Please verify database permissions and try again.")
        st.stop()
        
    except EmbeddingError as e:
        error_msg = f"Embedding generation error: {str(e)}"
        logger.error(error_msg)
        st.error(error_msg)
        st.info("Please check your Azure OpenAI configuration and try again.")
        st.stop()
        
    except Exception as e:
        error_msg = f"Unexpected error during initialization: {str(e)}"
        logger.error(error_msg, exc_info=True)
        st.error("An unexpected error occurred during system initialization.")
        st.error("Please check the logs for more details.")
        st.stop()


def main():
    """
    Main Streamlit application entry point.
    
    Sets up the Streamlit UI with:
    - Page configuration
    - Title and description
    - System initialization (cached)
    - Query input interface
    - Results display
    - Debug panel
    - Schema viewer
    
    Validates: Requirements 11.1, 15.5
    """
    # Configure Streamlit page
    st.set_page_config(
        page_title="Text-to-SQL Agent",
        page_icon="🔍",
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    # Title and description
    st.title("🔍 Text-to-SQL Agentic System")
    st.markdown("""
    Ask questions about your database in natural language, and get answers powered by AI.
    The system converts your questions to SQL, executes them safely, and returns results in plain English.
    """)
    
    # Initialize system (cached to avoid re-initialization on every interaction)
    if 'orchestrator' not in st.session_state:
        with st.spinner("Initializing system... This may take a moment."):
            orchestrator, schemas, settings = initialize_system()
            st.session_state.orchestrator = orchestrator
            st.session_state.schemas = schemas
            st.session_state.settings = settings
        st.success("System initialized successfully!")
    
    # Get components from session state
    orchestrator = st.session_state.orchestrator
    schemas = st.session_state.schemas
    
    # Sidebar: Schema viewer
    with st.sidebar:
        st.header("📊 Database Schema")
        st.markdown("View the available tables and their structure:")
        
        try:
            for table_name, table_schema in schemas.items():
                with st.expander(f"**{table_name.upper()}**"):
                    st.markdown("**Columns:**")
                    for col in table_schema.columns:
                        nullable = "NULL" if col.is_nullable else "NOT NULL"
                        st.markdown(f"- `{col.name}` ({col.data_type}, {nullable})")
                    
                    if table_schema.primary_keys:
                        st.markdown(f"**Primary Key:** {', '.join(table_schema.primary_keys)}")
                    
                    if table_schema.foreign_keys:
                        st.markdown("**Foreign Keys:**")
                        for fk in table_schema.foreign_keys:
                            st.markdown(f"- `{fk.column}` → {fk.referenced_table}.{fk.referenced_column}")
        except Exception as e:
            logger.error(f"Error rendering schema viewer: {e}", exc_info=True)
            st.error("An error occurred displaying the schema. Please refresh the page.")
    
    # Main content area
    st.header("💬 Ask a Question")
    
    # Sample questions
    st.markdown("**Try these sample questions:**")
    sample_questions = [
        "Show me all customers",
        "How many orders do we have?",
        "What are the top 5 most expensive products?",
        "Show me all orders from customer with ID 1",
        "What is the total revenue from all orders?",
        "List all products with their prices sorted by price descending"
    ]
    
    # Create columns for sample question buttons
    cols = st.columns(3)
    for idx, question in enumerate(sample_questions):
        col_idx = idx % 3
        with cols[col_idx]:
            if st.button(question, key=f"sample_{idx}", use_container_width=True):
                st.session_state.query_input = question
    
    # Query input
    query = st.text_area(
        "Enter your question:",
        value=st.session_state.get('query_input', ''),
        height=100,
        placeholder="e.g., Show me all customers who placed orders in the last month"
    )
    
    # Submit button
    if st.button("🚀 Submit Query", type="primary", use_container_width=True):
        if not query or query.strip() == "":
            st.warning("Please enter a question.")
        else:
            # Process query
            try:
                with st.spinner("Processing your query..."):
                    result = orchestrator.process_query(query)
                
                # Display results
                if result.success:
                    # Success: Display answer
                    st.success("✅ Query processed successfully!")
                    
                    st.markdown("### 📝 Answer")
                    st.markdown(result.answer)
                    
                    # Debug panel (expandable)
                    with st.expander("🔍 Debug Information"):
                        try:
                            st.markdown("#### Retrieved Schema Context")
                            st.code(result.debug_info.schema_context, language="text")
                            
                            st.markdown("#### Query Intent")
                            st.json({
                                "tables": result.debug_info.intent.tables,
                                "columns": result.debug_info.intent.columns,
                                "filters": [
                                    {
                                        "column": f.column,
                                        "operator": f.operator,
                                        "value": str(f.value)
                                    }
                                    for f in result.debug_info.intent.filters
                                ],
                                "aggregations": result.debug_info.intent.aggregations,
                                "sorting": {
                                    "column": result.debug_info.intent.sorting.column,
                                    "direction": result.debug_info.intent.sorting.direction
                                } if result.debug_info.intent.sorting else None,
                                "is_ambiguous": result.debug_info.intent.is_ambiguous
                            })
                            
                            st.markdown("#### Generated SQL")
                            st.code(result.debug_info.generated_sql, language="sql")
                            
                            st.markdown("#### Validation Result")
                            st.json({
                                "is_valid": result.debug_info.validation_result.is_valid,
                                "violations": result.debug_info.validation_result.violations
                            })
                            
                            st.markdown("#### Execution Time Breakdown")
                            st.json(result.debug_info.execution_time_ms)
                            
                            total_time = sum(result.debug_info.execution_time_ms.values())
                            st.markdown(f"**Total Execution Time:** {total_time:.2f}ms")
                        except Exception as e:
                            logger.error(f"Error rendering debug information: {e}", exc_info=True)
                            st.error("An error occurred displaying debug information.")
                    
                else:
                    # Error: Display error message
                    st.error("❌ Query processing failed")
                    st.error(result.error)
                    
                    # Debug panel for errors
                    with st.expander("🔍 Debug Information"):
                        try:
                            if result.debug_info.schema_context:
                                st.markdown("#### Retrieved Schema Context")
                                st.code(result.debug_info.schema_context, language="text")
                            
                            if result.debug_info.intent:
                                st.markdown("#### Query Intent")
                                st.json({
                                    "tables": result.debug_info.intent.tables,
                                    "columns": result.debug_info.intent.columns,
                                    "is_ambiguous": result.debug_info.intent.is_ambiguous,
                                    "clarification_needed": result.debug_info.intent.clarification_needed
                                })
                            
                            if result.debug_info.generated_sql:
                                st.markdown("#### Generated SQL")
                                st.code(result.debug_info.generated_sql, language="sql")
                            
                            if result.debug_info.validation_result:
                                st.markdown("#### Validation Result")
                                st.json({
                                    "is_valid": result.debug_info.validation_result.is_valid,
                                    "error_message": result.debug_info.validation_result.error_message,
                                    "violations": result.debug_info.validation_result.violations
                                })
                            
                            if result.debug_info.execution_time_ms:
                                st.markdown("#### Execution Time Breakdown")
                                st.json(result.debug_info.execution_time_ms)
                        except Exception as e:
                            logger.error(f"Error rendering debug information: {e}", exc_info=True)
                            st.error("An error occurred displaying debug information.")
            
            except Exception as e:
                logger.error(f"Unexpected error during query processing: {e}", exc_info=True)
                st.error("An unexpected error occurred while processing your query.")
                st.error("Please try again or contact support if the issue persists.")
    
    # Footer
    st.markdown("---")
    st.markdown("""
    <div style='text-align: center; color: gray; font-size: 0.9em;'>
        <p>Text-to-SQL Agentic System | Powered by Azure OpenAI & Semantic Kernel</p>
        <p>⚠️ Read-only access enforced with multiple security layers</p>
    </div>
    """, unsafe_allow_html=True)


if __name__ == "__main__":
    main()
