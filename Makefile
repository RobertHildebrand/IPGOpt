CXX ?= c++
CXXFLAGS ?= -O3 -std=c++17 -Wall -Wextra -Wpedantic

.PHONY: all clean test
all: bin/ipgopt bin/select bin/resources bin/strategic bin/implicit bin/bound bin/cover bin/complete

bin/ipgopt: src/main.cpp src/game.hpp src/core.hpp src/polish.inc src/damped.inc src/joint.inc src/approx.inc src/components.inc
	mkdir -p bin
	$(CXX) $(CXXFLAGS) $< -o $@

test: all
	python3 -m unittest discover -v -s tests

clean:
	rm -f bin/ipgopt bin/select bin/resources bin/strategic bin/implicit bin/bound bin/cover bin/complete

bin/select: src/select.cpp src/game.hpp src/core.hpp
	mkdir -p bin
	$(CXX) $(CXXFLAGS) $< -o $@

bin/resources: src/resources.cpp src/game.hpp src/core.hpp
	mkdir -p bin
	$(CXX) $(CXXFLAGS) $< -o $@

bin/strategic: src/strategic.cpp src/game.hpp src/core.hpp
	mkdir -p bin
	$(CXX) $(CXXFLAGS) $< -o $@

bin/implicit: src/implicit.cpp src/game.hpp src/core.hpp
	mkdir -p bin
	$(CXX) $(CXXFLAGS) $< -o $@

bin/bound: src/bound.cpp src/game.hpp src/core.hpp
	mkdir -p bin
	$(CXX) $(CXXFLAGS) $< -o $@

bin/cover: src/cover.cpp src/game.hpp src/core.hpp
	mkdir -p bin
	$(CXX) $(CXXFLAGS) $< -o $@

bin/complete: src/complete.cpp src/game.hpp src/core.hpp
	mkdir -p bin
	$(CXX) $(CXXFLAGS) $< -o $@
