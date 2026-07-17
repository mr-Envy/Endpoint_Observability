Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Running Static Analysis & Test Verification" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# 1. Lint Compliance
Write-Host "`n[1/4] Running Lint Compliance (flake8)..." -ForegroundColor Yellow
flake8 .
if ($LASTEXITCODE -eq 0) {
    Write-Host "Linting passed successfully!" -ForegroundColor Green
} else {
    Write-Host "Linting failed. Please fix formatting issues." -ForegroundColor Red
    exit $LASTEXITCODE
}

# 2. Security Scanning
Write-Host "`n[2/4] Running Security Vulnerability Scanning (bandit)..." -ForegroundColor Yellow
bandit -x ./tests -ll -r .
if ($LASTEXITCODE -eq 0) {
    Write-Host "Security scan passed successfully!" -ForegroundColor Green
} else {
    Write-Host "Security scan failed. Vulnerabilities detected." -ForegroundColor Red
    exit $LASTEXITCODE
}

# 3. Dependency Vulnerability Checks
Write-Host "`n[3/4] Running Dependency Scanning (safety)..." -ForegroundColor Yellow
safety check --file requirements.txt
if ($LASTEXITCODE -eq 0) {
    Write-Host "Dependency check passed successfully!" -ForegroundColor Green
} else {
    Write-Host "Dependency check found warnings or vulnerabilities." -ForegroundColor Red
    # Don't block local check on safety since dependency DB updates constantly
}

# 4. Execute Unit and Integration Test Suite
Write-Host "`n[4/4] Executing Test Suite & Coverage Reports (pytest)..." -ForegroundColor Yellow
python -m pytest --cov=. --cov-report=html --cov-report=term-missing
if ($LASTEXITCODE -eq 0) {
    Write-Host "All tests passed successfully!" -ForegroundColor Green
    Write-Host "HTML coverage report generated under 'htmlcov/index.html'." -ForegroundColor Cyan
} else {
    Write-Host "Test suite execution failed." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "`n==========================================" -ForegroundColor Green
Write-Host "Verification Complete! Ready for check-in." -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
