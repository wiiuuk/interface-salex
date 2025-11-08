# reset_simple.py
import sqlite3
import os
from datetime import datetime

def reset_simple():
    """Approche simple : recréer la table avec backup des données"""
    
    db_path = "your_database.db"  # Remplacez par le chemin de votre base
    
    if not os.path.exists(db_path):
        print("❌ Base de données non trouvée")
        return
    
    # Connexion directe à SQLite
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        print("🔁 Début de la reconstruction...")
        
        # 1. Sauvegarder les données existantes
        cursor.execute("SELECT * FROM chantiers")
        old_data = cursor.fetchall()
        print(f"📊 {len(old_data)} chantiers à migrer")
        
        # 2. Créer une table temporaire
        cursor.execute("""
            CREATE TABLE chantiers_new (
                id INTEGER PRIMARY KEY,
                nom VARCHAR(100) NOT NULL,
                adresse TEXT NOT NULL,
                latitude FLOAT,
                longitude FLOAT,
                date_debut DATE,
                date_fin DATE
            )
        """)
        
        # 3. Réinsérer les données avec conversion
        for row in old_data:
            id, nom, adresse, lat, lon, date_debut, date_fin = row
            
            # Conversion des dates
            new_date_debut = None
            new_date_fin = None
            
            if date_debut:
                try:
                    # Tenter de parser la date (format YYYY-MM-DD)
                    if '-' in date_debut and len(date_debut) >= 10:
                        new_date_debut = date_debut[:10]  # Prendre YYYY-MM-DD
                except:
                    pass
                    
            if date_fin:
                try:
                    if '-' in date_fin and len(date_fin) >= 10:
                        new_date_fin = date_fin[:10]
                except:
                    pass
            
            cursor.execute("""
                INSERT INTO chantiers_new (id, nom, adresse, latitude, longitude, date_debut, date_fin)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (id, nom, adresse, lat, lon, new_date_debut, new_date_fin))
        
        # 4. Remplacer l'ancienne table
        cursor.execute("DROP TABLE chantiers")
        cursor.execute("ALTER TABLE chantiers_new RENAME TO chantiers")
        
        conn.commit()
        print("✅ Reconstruction terminée avec succès!")
        
    except Exception as e:
        conn.rollback()
        print(f"❌ Erreur: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    reset_simple()