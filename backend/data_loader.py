import os
import pandas as pd

def load_mock_data():
    """Reads mock_data.xlsx and formats it into a concise context string for the LLM."""
    file_path = os.path.join(os.path.dirname(__file__), "mock_data.xlsx")
    
    if not os.path.exists(file_path):
        print(f"Warning: Mock data file not found at {file_path}. Returning empty context.")
        return "No product or order data available."

    try:
        # We assume the Excel file has two sheets: "Products" and "Orders"
        # If it's a single sheet, we'll just read that for now. 
        # For robustness in an MVP, we read all sheets or specific known sheets.
        
        xls = pd.ExcelFile(file_path)
        context_parts = []
        
        if "Products" in xls.sheet_names:
            products_df = pd.read_excel(xls, sheet_name="Products")
            products_str = "Products in Catalog:\n" + products_df.to_string(index=False)
            context_parts.append(products_str)
            
        if "Orders" in xls.sheet_names:
            orders_df = pd.read_excel(xls, sheet_name="Orders")
            orders_str = "Customer Orders:\n" + orders_df.to_string(index=False)
            context_parts.append(orders_str)
            
        # Fallback if specific sheet names aren't used
        if not context_parts:
            df = pd.read_excel(file_path)
            context_parts.append("E-Commerce Data:\n" + df.to_string(index=False))
            
        return "\n\n".join(context_parts)
        
    except Exception as e:
        print(f"Error loading dummy Excel data: {e}")
        return "Error loading dummy Excel data."

# Load the context globally when the module is imported
MOCK_CONTEXT = load_mock_data()
