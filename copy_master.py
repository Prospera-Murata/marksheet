import shutil
import os
src = r'C:\Users\PROSPERA75\Downloads\模範解答作成 - 模範解答_20260225_1725.pdf'
dst = 'Master.pdf'
if os.path.exists(src):
    shutil.copy(src, dst)
    print("Copied successfully.")
else:
    print("Not found natively.")
