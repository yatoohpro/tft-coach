import os
import tempfile

# Les tests n'utilisent jamais le vrai dossier de l'utilisateur (%APPDATA%\TFTCoach).
os.environ["TFTCOACH_HOME"] = tempfile.mkdtemp(prefix="tftcoach-tests-")
