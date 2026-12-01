import os

import mysql.connector
from dotenv import load_dotenv

load_dotenv()

config = {
    'host': os.getenv('DB_HOST', '127.0.0.1'),
    'port': int(os.getenv('DB_PORT', '3306')),
    'user': os.getenv('DB_USER', 'root'),
    'password': os.getenv('DB_PASSWORD', ''),
    'database': os.getenv('DB_NAME', 'vitiaconnect'),
}

def apply_schema():
    try:
        conn = mysql.connector.connect(**config)
        cursor = conn.cursor()
        
        with open('db/schema.sql', 'r', encoding='utf8') as f:
            sql_script = f.read()
            
        # Split by semicolon to execute each statement individually
        for statement in sql_script.split(';'):
            if statement.strip():
                cursor.execute(statement)
        
        conn.commit()
        print("Schema applied successfully.")
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Error applying schema: {e}")

if __name__ == "__main__":
    apply_schema()
