.PHONY: test demo

test:
	PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v

demo:
	python3 examples/build_demo.py --dest .demo/exam-prep --force
