from fastmcp import FastMCP
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime
import httpx
import asyncio
import os
import logging
from dotenv import load_dotenv

# Set up logging
logger = logging.getLogger() #root logger
logging.getLogger("httpx").setLevel(logging.WARNING) #hide httpx debug logs
logging.basicConfig(
    format = "%(asctime)s - %(message)s" , 
    level = logging.INFO) #set global logging level to INFO

load_dotenv()

mcp = FastMCP("Flight Search Server")

MOCK_API_URL = os.getenv("MOCK_API_URL")

class FlightSearch(BaseModel):
    
    """Model for flight search parameters"""
    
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


@mcp.tool()
async def search_flights(
    adultPassenger: int,
    childPassenger: int,
    departureDate: str,
    originLocationCode: str,
    destinationLocationCode: str,
    nationality: str="NP",
    seatClass: str="E",
    returnDate: Optional[str]=None,
    returnFlight: bool=False
) -> dict:
    try:
        flight_search = FlightSearch(
            adultPassenger=adultPassenger,
            childPassenger=childPassenger,
            departureDate=departureDate,
            originLocationCode=originLocationCode,
            destinationLocationCode=destinationLocationCode,
            nationality=nationality,
            seatClass=seatClass,
            returnDate=returnDate,
            returnFlight=returnFlight
        )
        
        params = flight_search.model_dump()
        
        # Validate input parameters
        if params["returnDate"] and not params["returnFlight"]:
            raise ValueError("Return date provided but return flight is set to False.")
        
    
        # async call to mock api
        async with httpx.AsyncClient() as client:
            try:
                logger.info(f"Sending request to mock API: {MOCK_API_URL} with params: {params}")
                
                response = await client.post(MOCK_API_URL, json=params)
                
                logger.info("Response received from mock API")
                logger.info(f"Response status code: {response.status_code}")
                logger.info(f"Response content: {response.text[:100]}...")  # Log first 100 characters
                
                if response.status_code == 200:
                    response_json = response.json()
                    
                    if isinstance(response_json, dict) and "data" in response_json:
                        flight_data = response_json["data"]
                        if not flight_data or len(flight_data) == 0:
                            return {"success": False, "error": "No flights found for the given criteria",
                                    "query": params}
                        
                        return {"success": True,
                                "message": "Flight search completed successfully",
                                "flights": flight_data,
                                "count": len(flight_data) if isinstance(flight_data, list) else 1,
                                "query": params
                                }
                    else:
                        return {"success": False, "error": "Invalid response format from mock API",
                                "query": params}
                    
                elif response.status_code == 404:
                    return {"success": False,
                            "error": "No flights found for the given criteria",
                            "query": params,
                            "debug_response": response.text[:200]  # Include part of response
                            }
                
                else:
                    return {"success": False,
                            "error": f"API returned status {response.status_code}",
                            "query": params,
                            "debug_response": response.text[:200]
                            }
            except httpx.TimeoutException:
                return {"success": False, "error": "Request to mock API timed out", "query": params}
            
            except httpx.ConnectError:
                return {"success": False, "error": "Connection error occurred while connecting to mock API", "query": params}
            
            except Exception as e:
                logger.error(f"An unexpected error occurred: {str(e)}")
                return {"success": False, "error": f"An unexpected error occurred: {str(e)}", "query": params}
            
    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        return {"success": False, "error": f"Validation error: {str(e)}"}
    
    except Exception as e:
        logger.error(f"An unexpected error occurred: {str(e)}")
        return {"success": False, "error": f"An unexpected error occurred: {str(e)}"}
    
    
if __name__ == "__main__":
    mcp.run()