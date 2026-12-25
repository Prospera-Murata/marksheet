import os
import shutil
import zipfile

# Source paths
base_dir = r"D:\workspace\marksheet"
dist_app_exe = os.path.join(base_dir, "dist", "app.exe")
master_json = os.path.join(base_dir, "master_layout.json")
layout_json = os.path.join(base_dir, "layout_config.json")
master_pdf = os.path.join(base_dir, "Master.pdf")

# Target zip file on Desktop
desktop_dir = r"C:\Users\PC110\Desktop"
zip_name = "マークシート採点アプリ_v0.2.8.zip"
zip_path = os.path.join(desktop_dir, zip_name)

# Create a temporary staging directory
staging_dir = os.path.join(base_dir, "temp_package")
if os.path.exists(staging_dir):
    shutil.rmtree(staging_dir)

target_app_dir = os.path.join(staging_dir, "app")
os.makedirs(target_app_dir)

# Copy the app.exe
print("Copying app.exe...")
shutil.copy2(dist_app_exe, target_app_dir)

# Copy required assets into the app directory
print("Copying assets...")
shutil.copy2(master_json, target_app_dir)
shutil.copy2(layout_json, target_app_dir)
shutil.copy2(master_pdf, target_app_dir)

# Create ZIP
print(f"Creating ZIP archive at {zip_path}...")
with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
    for root, dirs, files in os.walk(staging_dir):
        for file in files:
            file_path = os.path.join(root, file)
            # Make path relative to staging_dir so 'app' is the root folder in the zip
            arcname = os.path.relpath(file_path, staging_dir)
            zipf.write(file_path, arcname)

print("Cleaning up...")
shutil.rmtree(staging_dir)
print("Done!")

