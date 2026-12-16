# Nom du dossier pour l'environnement python
ENV_NAME := env

# OS detection
ifeq ($(OS),Windows_NT)
    PYTHON := python
    VENV_BIN := $(ENV_NAME)/Scripts
else
    PYTHON := python3
    VENV_BIN := $(ENV_NAME)/bin
endif

# Couleurs pour les messages
Color_Off='\033[0m'
RED := \033[0;31m
GREEN := \033[0;32m
YELLOW := \033[0;33m

# Identifiants du dépôt privé lu par ArgoCD (ignorés par Git) et leur modèle
REPO_CREDENTIALS := .argocd-repo-credentials.yaml
REPO_CREDENTIALS_TEMPLATE := .argocd-repo-credentials.example.yaml

.PHONY: create-py-env clean install-py-packages install-pre-commit create-repo-credentials setup-dev-env test build-trino

create-py-env: ## Créer un nouvel environnement python
	@echo "Création d'un environnement"
	$(PYTHON) -m venv $(ENV_NAME)
	@echo "$(GREEN)L'environnement a été créé$(Color_Off)"
	@echo "Activation du nouvel environnement"
	@echo "$(YELLOW)Exécuter dans votre terminal: source $(ENV_NAME)/bin/activate$(Color_Off)"

# =====================================================================
# Environnement de développement Python
# =====================================================================
install-py-packages: ## Installer les packages python
	@echo "Installation / Mise à jour de pip"
	$(VENV_BIN)/python -m pip install --upgrade pip
	@echo "Installation de uv"
	$(VENV_BIN)/python -m pip install uv
	$(VENV_BIN)/uv pip install --python $(VENV_BIN)/python -r requirements.txt
	@echo "$(GREEN)Les packages python ont été installés avec succès$(Color_Off)"

install-pre-commit: ## Installer pre-commit
	$(VENV_BIN)/pre-commit install

create-repo-credentials: ## Créer le fichier d'identifiants du dépôt ArgoCD à partir de son modèle, s'il n'existe pas
	@if [ -f $(REPO_CREDENTIALS) ]; then \
		echo "$(YELLOW)$(REPO_CREDENTIALS) existe déjà : il n'a pas été modifié$(Color_Off)"; \
	else \
		cp $(REPO_CREDENTIALS_TEMPLATE) $(REPO_CREDENTIALS) && chmod 600 $(REPO_CREDENTIALS) && \
		echo "$(GREEN)$(REPO_CREDENTIALS) a été créé à partir de $(REPO_CREDENTIALS_TEMPLATE)$(Color_Off)"; \
	fi

setup-dev-env: create-py-env install-py-packages install-pre-commit create-repo-credentials ## Configurer l'environnement de développement

test: ## Lancer les tests pytest
	$(VENV_BIN)/python -m pytest tests/

run-pre-commit: ## Lancer pre-commit sur tous les fichiers
	$(VENV_BIN)/pre-commit run --all-files

# =====================================================================
# Build les images Docker personnalisées des applications
# =====================================================================
build-trino: ## Build the custom Trino Docker image locally
	docker build -f images/trino/Dockerfile \
		--no-cache \
		-t trino-custom:latest .

build-superset: ## Build the custom Superset Docker image locally
	docker build -f images/superset/Dockerfile \
		--no-cache \
		-t superset-custom:latest .

build-airflow: ## Build the custom Airflow Docker image locally
	docker build -f images/airflow/Dockerfile \
		--no-cache \
		-t airflow-custom:latest .

build-polaris: ## Build the custom Polaris Docker image locally
	docker build -f images/polaris/Dockerfile \
		--no-cache \
		-t polaris-custom:latest .

# =====================================================================
# Déployer les applications sur le cluster Kubernetes
# =====================================================================

install-la-suite-donnee: ## Installer la suite de données sur le cluster Kubernetes
	@echo "Installation de la suite de données sur le cluster Kubernetes"
	$(VENV_BIN)/python3 install.py
	@echo "$(GREEN)La suite de données a été installée avec succès$(Color_Off)"

deploy-argocd: ## Déployer ArgoCD sur le cluster Kubernetes
	@echo "Déploiement d'ArgoCD sur le cluster Kubernetes"
	$(VENV_BIN)/ansible-playbook -i localhost ansible/playbooks/argocd.yaml
	@echo "$(GREEN)ArgoCD a été déployé avec succès$(Color_Off)"

deploy-argocd-cli: ## Déployer ArgoCD CLI sur le cluster Kubernetes
	@echo "Déploiement d'ArgoCD CLI sur le cluster Kubernetes"
	$(VENV_BIN)/ansible-playbook -i localhost ansible/playbooks/argocd-cli.yaml
	@echo "$(GREEN)ArgoCD CLI a été déployé avec succès$(Color_Off)"

init-databases: ## Initialiser la base de données de configuration
	@echo "Initialisation de la base de données de configuration"
	$(VENV_BIN)/ansible-playbook -i localhost ansible/playbooks/init-db.yaml
	@echo "$(GREEN)La base de données de configuration a été initialisée avec succès$(Color_Off)"

# =====================================================================
# Autres commandes utiles
# =====================================================================
clean: ## Nettoie les fichiers temporaires
	@echo "Nettoyage des fichiers temporaires"
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	@echo "$(GREEN)✓ Nettoyage terminé$(Color_Off)"
