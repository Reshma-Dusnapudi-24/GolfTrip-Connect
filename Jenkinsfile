// Local PoC pipeline for a Windows agent. It has NOT been run on a Jenkins server yet.
//
// The agent needs: Git Bash, Python 3.14, Node 22 or later, Google Chrome, the portable PostgreSQL 16 that
// scripts/dev.py expects under %LOCALAPPDATA%\GolfTripDevPostgres, and (for the report stage) the Jenkins Allure plugin.
// scripts/dev.py creates its own credentials beside that cluster; none are stored in this repository.
pipeline {
    agent { label 'windows' }

    options {
        timeout(time: 90, unit: 'MINUTES')
        disableConcurrentBuilds()  // the browser tests use fixed local ports and databases
    }

    environment {
        PY = 'backend\\.venv\\Scripts\\python.exe'
        BASH = '"C:\\Program Files\\Git\\bin\\bash.exe"'
        JUNIT_DIR = "${WORKSPACE}\\reports\\junit"
    }

    stages {
        stage('Set up') {
            steps {
                bat 'if exist reports rmdir /s /q reports'
                bat 'mkdir reports\\junit'
                bat 'python -m venv backend\\.venv'
                bat '%PY% -m pip install -q -r backend\\requirements.txt'
                dir('frontend') {
                    bat 'npm ci'
                }
                bat '%PY% scripts\\dev.py setup'
            }
        }
        stage('Static checks and build') {
            steps {
                dir('frontend') {
                    bat 'npx tsc -b'
                    bat 'npm run lint'
                    bat 'npm run build'
                }
            }
        }
        stage('Backend and API tests') {
            steps {
                bat '%BASH% -c "scripts/test_parallel.sh 4"'
            }
        }
        stage('Browser tests') {
            steps {
                bat '%PY% -m playwright install chromium firefox webkit'
                bat '%BASH% -c "scripts/test_e2e.sh"'
                bat '%BASH% -c "E2E_BROWSER=firefox SKIP_BUILD=1 scripts/test_e2e.sh"'
                bat '%BASH% -c "E2E_BROWSER=webkit SKIP_BUILD=1 scripts/test_e2e.sh"'
            }
        }
        stage('Backup and restore drill') {
            steps {
                bat '%PY% scripts\\dev.py run python scripts\\restore_drill.py'
            }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'reports/junit/*.xml'
            allure includeProperties: false, results: [[path: 'reports/junit']]
        }
        cleanup {
            bat '%PY% scripts\\dev.py stop'
        }
    }
}
