# check_dates.py
from database import SessionLocal
from sqlalchemy import text

def check_migration():
    db = SessionLocal()
    try:
        print("🔍 Vérification de la migration...")
        
        # Vérifier le schéma
        result = db.execute(text("""
            SELECT name, type FROM pragma_table_info('chantiers')
            WHERE name IN ('date_debut', 'date_fin')
        """))
        
        for col_name, col_type in result:
            print(f"Colonne {col_name}: {col_type}")
        
        # Vérifier quelques données
        result = db.execute(text("""
            SELECT id, nom, date_debut, date_fin 
            FROM chantiers 
            LIMIT 5
        """))
        
        print("\n📋 Exemples de données:")
        for row in result:
            print(f"ID {row[0]}: {row[1]} - Début: {row[2]} - Fin: {row[3]}")
            
    except Exception as e:
        print(f"❌ Erreur de vérification: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    check_migration()