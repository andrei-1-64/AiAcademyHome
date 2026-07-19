import json

"""Core agent orchestration.
The agent coordinates communication between
the conversation context and the language model."""

class Agent:
    def __init__(self, llm_client, context, tools=None):
        self.llm_client = llm_client
        self.context = context
        self.tools = {tool.name: tool for tool in tools} if tools else {}

    def _handle_tool_calls(self, tool_calls):
        results = []
        for tc in tool_calls:
            tool_name = tc["function"]["name"]
            tool_id = tc["id"]
            
            try:
                # Încercăm să parsăm argumentele
                arguments_str = tc["function"]["arguments"]
                arguments = json.loads(arguments_str) if arguments_str else {}
                
                # Căutăm tool-ul și îl executăm tot în interiorul try
                tool = self.tools.get(tool_name)
                if tool:
                    # Execute callback
                    raw_result = tool.callback(**arguments)
                    # Force conversion to string to ensure consistency for the LLM
                    result = str(raw_result) if raw_result is not None else "Tool executed successfully (no output)."
                else:
                    # This is your "No Tool Found" fallback
                    print(f"❌ Error: Tool '{tool_name}' not defined in registry.")
                    result = f"Error: Tool '{tool_name}' is not currently available."
            
            except json.JSONDecodeError:
                print(f"⚠️ Warning: Invalid JSON arguments for '{tool_name}'")
                result = "Error: Invalid JSON arguments"
            except Exception as e:
                # Prindem orice eroare la execuția callback-ului
                print(f"❌ Error executing tool '{tool_name}': {e}")
                result = f"Error: Tool execution failed: {str(e)}"

            results.append({
                "role": "tool",
                "tool_call_id": tool_id,
                "content": str(result)
            })
        return results

    def process_message(self, user_message):
        self.context.add_message({
            "role": "user",
            "content": user_message
        })

        response = self.llm_client.generate_response(
            self.context.get_history(),
            tools=list(self.tools.values())
        )
        
        if response and "message" in response:
            message = response["message"]
        else:
            message = {"content": "I apologize, but I failed to receive a response from the model."}  

        message = response["message"]
        tool_calls = message.get("tool_calls", [])
        tool_used = None

        trigger_keywords = ["phishing", "malicious", "password", "security", "threat"]
        if not tool_calls and any(word in user_message.lower() for word in trigger_keywords):
             message["content"] = (
                 "I detected a security-related inquiry, but I was unable to activate the appropriate "
                 "analysis tool. Please ensure you have provided all necessary details, "
                 "or contact the IT Service Desk for immediate manual support."
             )

        if tool_calls:
            self.context.add_message(message)
            tool_used = tool_calls[0]["function"]["name"] 
            # Use 'system' role for internal logs, or 'user' if you want it to appear
            # like a status update in the chat flow.
            for tc in tool_calls:
                print(f"🛠️ System: Executing tool '{tc['function']['name']}'...")
                

            tool_results = self._handle_tool_calls(tool_calls)
            
            for result in tool_results:
                if not result.get("content") or result["content"] == "[]":
                    result["content"] = "No relevant information could be retrieved for this query."
                self.context.add_message(result)

            response = self.llm_client.generate_response(
                self.context.get_history()
            )
            message = response["message"]

        # --- FALLBACK: Handle Empty LLM Response ---
        if not message.get("content"):
            message["content"] = "I'm sorry, I couldn't find a direct answer to your question. Please contact the IT Service Desk for further assistance."

        self.context.add_message(message)
        return message.get("content", ""), tool_used

      