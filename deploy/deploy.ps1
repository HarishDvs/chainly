# deploy.ps1 — push changes to EC2 in one command
# Usage: .\deploy.ps1

$TOKEN = Read-Host "GitHub token"
$EC2_IP = "51.20.254.184"

Write-Host "Pushing to GitHub..." -ForegroundColor Yellow
git add .
git commit -m "update"
git push "https://HarishDvs:$TOKEN@github.com/HarishDvs/cppe-project.git" main --force

Write-Host "Done! Now in EC2 terminal run:" -ForegroundColor Green
Write-Host "  cd ~/app && git pull && sudo pkill -f uvicorn; python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 &" -ForegroundColor Cyan
