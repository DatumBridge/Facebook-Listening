import os
import json
from typing import Annotated, Literal, TypedDict
from langchain_core.messages import HumanMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langgraph.graph.message import add_messages
from loguru import logger
from tenacity import retry, stop_after_attempt, retry_if_exception_type, wait_exponential

from tools.crawler_tool import crawler_tools
from tools.storage_tool import storage_tools
from tools.analysis_tool import analysis_tools
from core.llm import aihub_llm_factory, token_manager, TokenExpiredError

from dotenv import load_dotenv
load_dotenv()

# Combine all tools
ALL_TOOLS = crawler_tools + storage_tools + analysis_tools

class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


class SocialListeningAgent:
    def __init__(self):
        # Use shared LLM factory from core
        self.llm_factory = aihub_llm_factory
        self.token_manager = token_manager
        
        # Store conversation history (last 2 Q&A pairs = 4 messages)
        self.conversation_history: list[BaseMessage] = []
        
        # Build Graph
        self.graph = self._build_graph()
        
        logger.info(f"SocialListeningAgent initialized with AIHub model: {self.llm_factory.model_id}")
    
    def _create_llm_with_tools(self):
        """Create ChatOpenAI instance with tools bound using shared factory"""
        return self.llm_factory.create_langchain_llm_with_tools(
            tools=ALL_TOOLS, 
            model_id="f44fe41d-6b0b-4356-9d87-e8fbabad7afc", # Sonnet 4
            temperature=0.2
        )

    def _build_graph(self):
        workflow = StateGraph(AgentState)
        
        # Define nodes
        workflow.add_node("agent", self._agent_node)
        workflow.add_node("tools", self._tools_node)
        
        # Define edges
        workflow.set_entry_point("agent")
        
        workflow.add_conditional_edges(
            "agent",
            self._should_continue,
            {
                "continue": "tools",
                "end": END
            }
        )
        
        workflow.add_edge("tools", "agent")
        
        return workflow.compile()

    @retry(
        stop=stop_after_attempt(2),
        retry=retry_if_exception_type(TokenExpiredError),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        before_sleep=lambda retry_state: logger.warning(
            f"Token expired, refreshing and retrying... (attempt {retry_state.attempt_number})"
        )
    )
    async def _agent_node(self, state: AgentState):
        """Agent node with automatic token refresh on 401 errors"""
        logger.debug("Agent thinking...")
        messages = state["messages"]
        
        # Inject conversation history before current messages for context
        messages_with_history = []
        if self.conversation_history:
            messages_with_history.extend(self.conversation_history)
            logger.debug(f"Injecting {len(self.conversation_history)} history messages for context")
        messages_with_history.extend(messages)
        
        try:
            # Create fresh LLM with current token each time
            llm_with_tools = self._create_llm_with_tools()
            response = await llm_with_tools.ainvoke(messages_with_history)
            return {"messages": [response]}
        except Exception as e:
            error_str = str(e).lower()
            # Check for authentication errors (401)
            if "401" in error_str or "unauthorized" in error_str or "authentication" in error_str:
                logger.warning("Token expired or invalid, invalidating and retrying...")
                self.token_manager.invalidate_token()
                raise TokenExpiredError(f"Token expired: {e}")
            raise
    
    async def _tools_node(self, state: AgentState):
        """Custom tools node with detailed debug logging"""
        messages = state["messages"]
        last_message = messages[-1]
        
        outputs = []
        
        for tool_call in last_message.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            tool_id = tool_call["id"]
            
            logger.debug("="*60)
            logger.debug(f"🔧 CALLING TOOL: {tool_name}")
            logger.debug(f"📥 INPUT: {json.dumps(tool_args, indent=2, ensure_ascii=False)}")
            
            # Find and execute the tool
            tool_func = None
            for tool in ALL_TOOLS:
                if tool.name == tool_name:
                    tool_func = tool
                    break
            
            if tool_func:
                try:
                    # Execute tool
                    result = await tool_func.ainvoke(tool_args)
                    
                    # Log output (truncate if too long)
                    result_str = str(result)
                    if len(result_str) > 500:
                        logger.debug(f"📤 OUTPUT: {result_str[:500]}... (truncated)")
                    else:
                        logger.debug(f"📤 OUTPUT: {result_str}")
                    
                    logger.success(f"✅ Tool '{tool_name}' executed successfully")
                    
                    outputs.append(
                        ToolMessage(
                            content=str(result),
                            tool_call_id=tool_id,
                            name=tool_name
                        )
                    )
                except Exception as e:
                    error_msg = f"Error executing tool '{tool_name}': {str(e)}"
                    logger.error(f"❌ {error_msg}")
                    
                    outputs.append(
                        ToolMessage(
                            content=error_msg,
                            tool_call_id=tool_id,
                            name=tool_name
                        )
                    )
            else:
                error_msg = f"Tool '{tool_name}' not found"
                logger.error(f"❌ {error_msg}")
                outputs.append(
                    ToolMessage(
                        content=error_msg,
                        tool_call_id=tool_id,
                        name=tool_name
                    )
                )
            
            logger.debug("="*60)
        
        return {"messages": outputs}
    def _should_continue(self, state: AgentState) -> Literal["continue", "end"]:
        messages = state["messages"]
        last_message = messages[-1]
        
        if last_message.tool_calls:
            logger.debug(f"Agent decided to call tools: {len(last_message.tool_calls)}")
            return "continue"
        
        logger.debug("Agent decided to end.")
        return "end"

    async def ainvoke(self, query: str):
        """Run the agent asynchronously with a query"""
        logger.info(f"Invoking agent with query: {query}")
        
        # Create user message
        user_message = HumanMessage(content=query)
        
        # Run the graph (history is injected in _agent_node)
        result = await self.graph.ainvoke({"messages": [user_message]})
        
        # Extract plain text from the final response
        final_message = result["messages"][-1]
        if hasattr(final_message, 'content'):
            content = final_message.content
            # If content is a list (like in your case), extract text from it
            if isinstance(content, list):
                text_parts = []
                for item in content:
                    if isinstance(item, dict) and 'text' in item:
                        text_parts.append(item['text'])
                    elif isinstance(item, str):
                        text_parts.append(item)
                response_text = '\n'.join(text_parts)
            else:
                response_text = str(content)
        else:
            response_text = str(final_message)
        
        # Update conversation history - keep only user queries and final responses
        self.conversation_history.append(user_message)
        self.conversation_history.append(final_message)
        
        # Keep only last 2 Q&A pairs (4 messages)
        if len(self.conversation_history) > 4:
            self.conversation_history = self.conversation_history[-4:]
        
        logger.debug(f"Conversation history updated: {len(self.conversation_history)} messages")
        
        return response_text

# Global instance
social_agent = SocialListeningAgent()
