.PHONY: flash bridge all flash-ring40 bridge-ring40

all: flash bridge

flash:
	@echo "Flashing movement sketch..."
	@pio run -t upload -d sketches/movement

bridge:
	@echo "Starting chess bridge..."
	@python3 software/chess_bridge/main.py

# 40 x 40 cm board: 40 mm squares with a ring of capture squares.
flash-ring40:
	@echo "Flashing movement sketch (ring40 layout)..."
	@pio run -t upload -d sketches/movement -e ring40

bridge-ring40:
	@echo "Starting chess bridge (ring40 layout)..."
	@python3 software/chess_bridge/main.py --layout ring40

test-knight:
	@echo "Testing knight move (f3 to d4)..."
	@echo "f3d4" | python3 software/chess_bridge/main.py
