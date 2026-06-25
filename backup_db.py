import os
import sqlite3
import shutil
import zipfile
import datetime
import time
import glob

# Rutas
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_SOURCE = os.path.join(BASE_DIR, "database", "apishoes.db")
BACKUP_DIR = "C:\\Backups_APIShoes"

def cleanup_old_backups(days=30):
    """Elimina los backups más antiguos de X días para no llenar el disco"""
    now = time.time()
    cutoff = now - (days * 86400)
    
    zip_files = glob.glob(os.path.join(BACKUP_DIR, "*.zip"))
    for file_path in zip_files:
        if os.path.getmtime(file_path) < cutoff:
            try:
                os.remove(file_path)
                print(f"Eliminado backup antiguo: {file_path}")
            except Exception as e:
                print(f"Error al eliminar {file_path}: {e}")

def create_backup():
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
        
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    temp_db = os.path.join(BACKUP_DIR, "temp_backup.db")
    final_zip = os.path.join(BACKUP_DIR, f"backup_apishoes_{timestamp}.zip")
    
    print(f"Iniciando backup seguro de APIShoes...")
    
    try:
        # 1. Copia segura a un archivo temporal usando sqlite3 API (bloquea y copia consistente)
        # Nos conectamos a la BD origen
        source = sqlite3.connect(DB_SOURCE)
        
        # Nos conectamos a la BD destino (temporal)
        dest = sqlite3.connect(temp_db)
        
        # Ejecutamos la copia atómica de SQLite
        with source, dest:
            source.backup(dest)
            
        dest.close()
        source.close()
        print("Copia a nivel de base de datos exitosa.")
        
        # 2. Comprimir el archivo temporal
        with zipfile.ZipFile(final_zip, 'w', zipfile.ZIP_DEFLATED) as zipf:
            zipf.write(temp_db, arcname="apishoes.db")
        
        print(f"Backup comprimido exitosamente en: {final_zip}")
        
    except Exception as e:
        print(f"Error crítico durante el backup: {e}")
    finally:
        # Limpiar el archivo temporal
        if os.path.exists(temp_db):
            os.remove(temp_db)
            
    # Limpiar backups antiguos (mantener 30 días por defecto)
    cleanup_old_backups(days=30)
    print("Operación de mantenimiento finalizada.")

if __name__ == "__main__":
    create_backup()
    time.sleep(3)
