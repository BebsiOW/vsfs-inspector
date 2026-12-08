CC = gcc
CFLAGS = -std=c11 -Wall -Wextra -Wpedantic -Werror -O2 -g
TARGET = statimg
PYTHON = python3

.PHONY: all clean test test-sanitize test-valgrind

all: $(TARGET)

$(TARGET): statimg.c vsfs.h
	$(CC) $(CFLAGS) -o $@ statimg.c

test: $(TARGET)
	$(PYTHON) tests/verify.py ./$(TARGET)

statimg-sanitize: statimg.c vsfs.h
	$(CC) -std=c11 -Wall -Wextra -Wpedantic -Werror -O1 -g \
		-fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie -no-pie -o $@ statimg.c

test-sanitize: statimg-sanitize
	$(PYTHON) tests/verify.py ./statimg-sanitize

test-valgrind: $(TARGET)
	valgrind --leak-check=full --show-leak-kinds=all --error-exitcode=99 \
		./$(TARGET) test_imgs/clean.img

clean:
	rm -f $(TARGET) statimg-sanitize
