.PHONY: install install-ai run test eval docker
install:
	pip install -r requirements.txt
install-ai:
	pip install -r requirements-ai.txt --extra-index-url https://download.pytorch.org/whl/cpu
run:
	uvicorn app.main:app --reload --port 8000
test:
	pytest
eval:
	python scripts/evaluate_food.py --images data/eval_images --labels data/eval_labels.csv
docker:
	docker build -t healthy-life-ai .
