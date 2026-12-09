pipeline {
    agent any

    environment {
        IMAGE_NAME = 'daily-study-planner'
        CONTAINER_NAME = 'daily-study-planner'
        APP_PORT = '5000'
    }

    stages {

        stage('Checkout') {
            steps {
                echo 'Downloading Daily Study Planner source from GitHub...'
                checkout scm
            }
        }

        stage('Syntax Check') {
            steps {
                echo 'Checking Python application syntax...'
                sh '''
                    python3 -m py_compile app.py
                '''
            }
        }

        stage('Build Docker Image') {
            steps {
                echo 'Building Docker image for Daily Study Planner...'
                sh '''
                    docker build -t ${IMAGE_NAME}:latest .
                '''
            }
        }

        stage('Test Application') {
            steps {
                echo 'Running automated unit and API tests inside container...'
                sh '''
                    docker run --rm ${IMAGE_NAME}:latest python -m unittest discover -s tests -v
                '''
            }
        }

        stage('Deploy Application') {
            steps {
                echo 'Deploying Daily Study Planner container on AWS EC2...'
                sh '''
                    docker rm -f ${CONTAINER_NAME} || true

                    docker run -d \
                    --name ${CONTAINER_NAME} \
                    -p ${APP_PORT}:5000 \
                    --restart unless-stopped \
                    ${IMAGE_NAME}:latest
                '''
            }
        }
    }

    post {
        success {
            echo 'Daily Study Planner CI/CD pipeline completed successfully!'
        }

        failure {
            echo 'Pipeline failed. Check the Jenkins console output.'
        }
    }
}
