import os
import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
from sklearn.preprocessing import StandardScaler
from datetime import datetime
import logging
from typing import List, Dict, Any, Optional, Tuple
import asyncio

logger = logging.getLogger(__name__)

class MLService:
    """Machine Learning service for training and prediction"""
    
    def __init__(self, models_dir: str = None):
        self.models_dir = models_dir or os.getenv("MODELS_DIR", "/app/models")
        self.model = None
        self.scaler = None
        self.current_version = None
        
        # Ensure models directory exists
        os.makedirs(self.models_dir, exist_ok=True)
        logger.info(f"ML Service initialized with models directory: {self.models_dir}")
    
    async def train_model(self, features: List[List[float]], labels: List[bool]) -> Dict[str, Any]:
        """Train a binary classifier on the provided data"""
        
        # Convert to numpy arrays
        X = np.array(features)
        y = np.array(labels)
        
        logger.info(f"Training model with {len(X)} samples, {len(X[0])} features")
        
        # Split data
        if len(X) < 4:
            # Not enough data for proper split, use all data for training
            X_train, X_val, y_train, y_val = X, X, y, y
            logger.warning("Insufficient data for train/val split, using all data for both")
        else:
            X_train, X_val, y_train, y_val = train_test_split(
                X, y, test_size=0.2, random_state=42, stratify=y
            )
        
        # Feature scaling
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_val_scaled = scaler.transform(X_val)
        
        # Try different models and select the best one
        models = {
            "logistic_regression": LogisticRegression(random_state=42, max_iter=1000),
            "hist_gradient_boosting": HistGradientBoostingClassifier(random_state=42)
        }
        
        best_model = None
        best_score = 0
        best_model_name = None
        
        for name, model in models.items():
            try:
                # Train model
                model.fit(X_train_scaled, y_train)
                
                # Evaluate
                val_pred = model.predict(X_val_scaled)
                accuracy = accuracy_score(y_val, val_pred)
                
                logger.info(f"{name} accuracy: {accuracy:.4f}")
                
                if accuracy > best_score:
                    best_score = accuracy
                    best_model = model
                    best_model_name = name
                    
            except Exception as e:
                logger.error(f"Error training {name}: {str(e)}")
                continue
        
        if best_model is None:
            raise Exception("No model could be trained successfully")
        
        # Calculate detailed metrics
        val_pred = best_model.predict(X_val_scaled)
        val_pred_proba = best_model.predict_proba(X_val_scaled)[:, 1]
        
        metrics = {
            "accuracy": float(accuracy_score(y_val, val_pred)),
            "precision": float(precision_score(y_val, val_pred, zero_division=0)),
            "recall": float(recall_score(y_val, val_pred, zero_division=0)),
            "f1_score": float(f1_score(y_val, val_pred, zero_division=0)),
            "model_type": best_model_name,
            "training_samples": len(X_train),
            "validation_samples": len(X_val)
        }
        
        # Generate version
        version = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
        
        # Save model and scaler
        model_path = os.path.join(self.models_dir, f"model_{version}.pkl")
        scaler_path = os.path.join(self.models_dir, f"scaler_{version}.pkl")
        
        try:
            # Run in thread pool to avoid blocking
            await asyncio.get_event_loop().run_in_executor(
                None, joblib.dump, best_model, model_path
            )
            await asyncio.get_event_loop().run_in_executor(
                None, joblib.dump, scaler, scaler_path
            )
            
            # Update current model
            self.model = best_model
            self.scaler = scaler
            self.current_version = version
            
            logger.info(f"Model {version} trained and saved successfully")
            
            return {
                "version": version,
                "path": model_path,
                "metrics": metrics
            }
            
        except Exception as e:
            logger.error(f"Error saving model: {str(e)}")
            raise Exception(f"Failed to save trained model: {str(e)}")
    
    async def load_latest_model(self) -> bool:
        """Load the latest trained model from disk"""
        try:
            # Find latest model files
            model_files = [f for f in os.listdir(self.models_dir) if f.startswith("model_") and f.endswith(".pkl")]
            
            if not model_files:
                logger.info("No trained models found")
                return False
            
            # Sort by version (timestamp)
            model_files.sort(reverse=True)
            latest_model_file = model_files[0]
            
            # Extract version
            version = latest_model_file.replace("model_", "").replace(".pkl", "")
            
            # Load model and scaler
            model_path = os.path.join(self.models_dir, latest_model_file)
            scaler_path = os.path.join(self.models_dir, f"scaler_{version}.pkl")
            
            if not os.path.exists(scaler_path):
                logger.error(f"Scaler file not found: {scaler_path}")
                return False
            
            # Load in thread pool
            self.model = await asyncio.get_event_loop().run_in_executor(
                None, joblib.load, model_path
            )
            self.scaler = await asyncio.get_event_loop().run_in_executor(
                None, joblib.load, scaler_path
            )
            self.current_version = version
            
            logger.info(f"Loaded model version {version}")
            return True
            
        except Exception as e:
            logger.error(f"Error loading model: {str(e)}")
            return False
    
    def predict(self, features: List[float]) -> Dict[str, Any]:
        """Make a prediction using the loaded model"""
        if not self.is_model_loaded():
            raise Exception("No model is currently loaded")
        
        try:
            # Convert to numpy array and reshape
            X = np.array(features).reshape(1, -1)
            
            # Scale features
            X_scaled = self.scaler.transform(X)
            
            # Make prediction
            prediction = self.model.predict(X_scaled)[0]
            probability = self.model.predict_proba(X_scaled)[0, 1]
            
            return {
                "version": self.current_version,
                "prediction": bool(prediction),
                "probability": float(probability)
            }
            
        except Exception as e:
            logger.error(f"Error making prediction: {str(e)}")
            raise Exception(f"Prediction failed: {str(e)}")
    
    def is_model_loaded(self) -> bool:
        """Check if a model is currently loaded"""
        return self.model is not None and self.scaler is not None
    
    def get_current_version(self) -> Optional[str]:
        """Get the current model version"""
        return self.current_version