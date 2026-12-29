.PHONY: demo verify test deck unslop

demo:
	./scripts/start_demo.sh

verify:
	bash .agents/skills/verify-truepnl/scripts/run_verify.sh

test:
	.venv/bin/pytest packages/contracts/tests packages/quant_engine/tests packages/parser_fsm/tests packages/telegram_archive/tests infra/tests services/api/tests tests/formal -q && npm --prefix apps/web run typecheck && npm --prefix apps/web run test

deck:
	.venv/bin/python submission/generate_pitch_deck.py

unslop:
	python3 .agents/skills/unslop/scripts/check_unslop.py README.md SUBMISSION.md submission/KAGGLE_WRITEUP.md submission/VOICEOVER_SCRIPT_STAR.md IMPLEMENTATION_LEDGER.md plan/ research/
