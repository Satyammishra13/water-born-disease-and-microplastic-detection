import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier
from sklearn.metrics import accuracy_score
import joblib
import os
import re

def clean_col_names(df):
    """
    Cleans and standardizes DataFrame column names.
    - Converts to lowercase
    - Replaces newlines and spaces with underscores
    - Removes special characters
    """
    clean_columns = []
    for col in df.columns:
        new_col = col.lower()
        new_col = re.sub(r'\n', '_', new_col)
        new_col = re.sub(r'[^a-z0-9_]', '_', new_col)
        new_col = re.sub(r'__+', '_', new_col)
        new_col = new_col.strip('_')
        clean_columns.append(new_col)
    df.columns = clean_columns
    return df

def load_and_prepare_data(filepath='data/Water_pond_tanks_2021.csv'):
    """
    Loads, cleans, and prepares the water quality data for model training.
    """
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Dataset not found at {filepath}")
        
    df = pd.read_csv(filepath)
    df = clean_col_names(df)
    
    # Standardize column names for consistent access
    rename_map = {
        'fecal_coliform_mpn_100ml_max': 'fecal_coliform_max',
        'total_coliform_mpn_100ml_max': 'total_coliform_max',
        'bod_mg_l_max': 'bod_max',
        'dissolved_oxygen_mg_l_min': 'do_min'
    }
    df.rename(columns=rename_map, inplace=True)
    
    # Ensure required columns exist
    required_cols = list(rename_map.values())
    if not all(col in df.columns for col in required_cols):
        raise ValueError("One or more required columns are missing after cleaning.")

    # Fill missing numeric values with the column median
    for col in required_cols:
        if pd.api.types.is_numeric_dtype(df[col]):
            median_val = df[col].median()
            df[col].fillna(median_val, inplace=True)
            
    return df

def create_disease_risk_label(df):
    """
    Engineers the 'disease_risk' target variable based on fecal coliform levels.
    """
    conditions = [
        (df['fecal_coliform_max'] <= 100),
        (df['fecal_coliform_max'] > 100) & (df['fecal_coliform_max'] <= 1000),
        (df['fecal_coliform_max'] > 1000) & (df['fecal_coliform_max'] <= 10000),
        (df['fecal_coliform_max'] > 10000)
    ]
    risk_levels = ['Low', 'Medium', 'High', 'Severe']
    df['disease_risk'] = pd.Series(np.select(conditions, risk_levels, default='Low'))
    return df

def train_and_save_model(df):
    """
    Trains a Decision Tree Classifier, evaluates it, and saves it to a file.
    """
    features = ['fecal_coliform_max', 'total_coliform_max', 'bod_max', 'do_min']
    target = 'disease_risk'
    
    X = df[features]
    y = df[target]
    
    # Use stratify to maintain the same proportion of labels in train and test sets
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    
    model = DecisionTreeClassifier(random_state=42, class_weight='balanced', max_depth=10)
    model.fit(X_train, y_train)
    
    y_pred = model.predict(X_test)
    accuracy = accuracy_score(y_test, y_pred)
    print(f"Disease Risk Model trained successfully.")
    print(f"Model Accuracy on Test Data: {accuracy:.2f}")
    
    # Ensure the 'models' directory exists
    os.makedirs('models', exist_ok=True)
    
    # Save the trained model
    model_path = 'models/disease_risk_model.pkl'
    joblib.dump(model, model_path)
    print(f"Model saved to '{model_path}'")

if __name__ == '__main__':
    print("Starting model training process...")
    try:
        # Step 1: Load and prepare data
        water_data_df = load_and_prepare_data()
        
        # Step 2: Create the target label for disease risk
        water_data_df = create_disease_risk_label(water_data_df)
        
        # Step 3: Train the disease risk model and save it
        train_and_save_model(water_data_df)
        
        print("\nModel training complete.")
    except (FileNotFoundError, ValueError) as e:
        print(f"\nError during training: {e}")