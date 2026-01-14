from fastapi import FastAPI
from pydantic import BaseModel, Field , field_validator , ValidationError
from typing import Optional
from datetime import datetime
import google.generativeai as genai
import os
from dotenv import load_dotenv
import json
import logging
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv()

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Flight Search API")

# Configure Gemini properly
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

# Generation config with rate limiting
generation_config = {
    "temperature": 0.1,
    "top_p": 1.0,
    "top_k": 40,
    "max_output_tokens": 2048,  # Limit output tokens
}

safety_settings = [
    {
        "category": "HARM_CATEGORY_HARASSMENT",
        "threshold": "BLOCK_MEDIUM_AND_ABOVE",
    },
    {
        "category": "HARM_CATEGORY_HATE_SPEECH",
        "threshold": "BLOCK_MEDIUM_AND_ABOVE",
    },
]

model = genai.GenerativeModel(
    os.getenv("MODEL_NAME"),
    generation_config=generation_config,
    safety_settings=safety_settings
)


class SearchRequest(BaseModel):
    adultPassenger : int = Field(default = 1 , ge = 1 , description = "Number of adult passengers -> minimum 1")
    childPassenger : int = Field(default = 0 , ge = 0 , description = "Number of child passengers")
    departureDate : str = Field(description = "Departure date in YYYY-MM-DD format")
    returnDate : Optional[str] = Field(None , description = "Return date in YYYY-MM-DD format")
    originLocationCode : str = Field(description = "3-letter origin airport code -> e.g., 'KTM'")
    destinationLocationCode : str = Field(description = "3-letter destination airport code -> e.g., 'PKR'")
    nationality : str = Field(default = "NP" , description = "2-letter nationality code -> e.g., 'NP'")
    seatClass : str = Field(default = "E" , description = "Seat class: E (Economy), B (Business), or F (First)")
    returnFlight : bool = Field(default = False , description = "Whether this is a return flight")
    
    @field_validator('departureDate', 'returnDate')
    @classmethod
    def validate_date_format(cls, v):
        if v is None:
            return v
        try:
            datetime.strptime(v, "%Y-%m-%d")
            return v
        except ValueError:
            raise ValueError(f"Date must be in YYYY-MM-DD format")
        
    @field_validator('originLocationCode', 'destinationLocationCode', 'nationality', 'seatClass')
    @classmethod
    def uppercase_codes(cls, v):
        return v.upper() if v else v
    
    class Config:
        json_schema_extra = {
            "example": {
                "originLocationCode": "KTM",
                "destinationLocationCode": "PKR",
                "departureDate": "2026-01-13",
                "returnDate": None,
                "adultPassenger": 1,
                "childPassenger": 0,
                "nationality": "NP",
                "seatClass": "E",
                "returnFlight": False
            }
        }

class ChatRequest(BaseModel):
       message: str = Field(description="Natural language flight search query")
       


def parse_query_response(query : str) -> dict:
    """
    Use gemini to parse user query into structured flight search parameters."""
    
    parse_prompt = f"""
    You are an expert at extracting structured flight search parameters from user queries.
    
    Convert the user's natural language query into a JSON object.

Common airport codes:
- Kathmandu: KTM
- Pokhara: PKR
- Delhi: DEL
- Mumbai: BOM
- Bangalore: BLR

Rules:
1. Output ONLY valid JSON, no explanations
2. Use null for missing values
3. Dates must be in YYYY-MM-DD format
4. Use 3-letter IATA codes for airports
5. seatClass: "E" (Economy), "B" (Business), "F" (First)
6. nationality: 2-letter country code (default "NP")
7. Set returnFlight to true if return date is mentioned

JSON schema:
{{
  "originLocationCode": "string (3 letters)",
  "destinationLocationCode": "string (3 letters)",
  "departureDate": "YYYY-MM-DD",
  "returnDate": "YYYY-MM-DD or null",
  "adultPassenger": 1,
  "childPassenger": 0,
  "nationality": "NP",
  "seatClass": "E",
  "returnFlight": false
}}

User query: {query}

Output only the JSON:
    """
    
    try:
        response = model.generate_content(parse_prompt)
        response_text = response.text.strip() if response.text else ""
        print(response_text)
        
        # Handle empty response
        if not response_text:
            logging.info(f"Empty response from Gemini")
            return {
                "error": "Empty response from Gemini"
            }
        
        try:
            parsed_data = json.loads(response_text)
        except json.JSONDecodeError:
            try:
                cleaned = clean_json_response(response_text)
                parsed_data = json.loads(cleaned)
            except json.JSONDecodeError:
                return {
                    "error": "Failed to parse JSON response",
                    "errorType": "JSON_PARSE_ERROR"
                }
        logging.info(f"Extracted flight parameters: {parsed_data}")       
        return parsed_data
    
    except Exception as e:
        logging.error(f"Extraction error: {str(e)}")
        return {
            "error": f"Failed to parse message: {str(e)}",
            "errorType": "UNKNOWN_ERROR"
        }
         
def clean_json_response(response_text: str) -> str:
    """
    Clean LLM response to extract valid JSON.
    Handles markdown code blocks, extra whitespace, and common formatting issues.
    
    Args:
        response_text: Raw response from LLM
        
    Returns:
        Cleaned JSON string
    """
    # Remove markdown code blocks (```json ... ``` or ``` ... ```)
    if response_text.startswith("```"):
        # Remove opening markdown block
        response_text = response_text.split("```", 1)[1]
        # Remove closing markdown block
        if "```" in response_text:
            response_text = response_text.rsplit("```", 1)[0]
    
    # Remove language identifier if present (e.g., "json" after ```)
    if response_text.lower().startswith("json"):
        response_text = response_text[4:]
    
    # Strip whitespace
    response_text = response_text.strip()
    
    return response_text

async def call_mcp_tool(flight_params: dict) -> dict:
    """
    Call MCP server tool to search flights
    """
    
    try:
        # Filter out null values from flight parameters
        filtered_params = {k: v for k, v in flight_params.items() if v is not None}
        
        logging.info(f"Calling MCP tool with filtered params: {filtered_params}")
        
        # Setup MCP client to connect to server.py
        server_params = StdioServerParameters(
            command="python",
            args=[os.path.join(os.getcwd(), "server.py")],
            env=None
        )
        
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                
                # Call the search_flights tool
                result = await session.call_tool(
                    "search_flights",
                    arguments=filtered_params
                )
                
                # Parse the result
                if result.content:
                    # Extract the text from MCP response and parse JSON
                    if isinstance(result.content, list) and len(result.content) > 0:
                        text_content = result.content[0].text if hasattr(result.content[0], 'text') else str(result.content[0])
                        try:
                            return json.loads(text_content)
                        except json.JSONDecodeError:
                            return {"success": False, "error": "Failed to parse MCP response", "raw": text_content}
                    return result.content
                else:
                    return {
                        "success": False,
                        "error": "No response from MCP tool"
                    }
                    
    except Exception as e:
        logging.error(f"Error calling MCP tool: {str(e)}")
        return {
            "success": False,
            "error": f"Error calling MCP tool: {str(e)}"
        }

@app.get("/")
def root():
    return {"message": "MCP Demo Server is running"}
 
@app.post("/chat")
async def chat(request: ChatRequest):
    """
    User Query Structure:
    "I want to find a flight from KTM to PKR on 2026-01-13 for 1 adult in economy class."   
    """
    extraction = parse_query_response(request.message)
    
    if extraction.get("error"):
       return {"success": False, "error": extraction["error"]}
   
    try:
        # Validate extracted parameters using SearchRequest model
        validated_params = SearchRequest(**extraction)
        result = await call_mcp_tool(validated_params.model_dump())  
        
    except ValidationError as e:
        logging.error(f"Validation error: {str(e)}")
        return {"success": False, "error": f"Validation error: {str(e)}"} 
    
    return result

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("API_PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)