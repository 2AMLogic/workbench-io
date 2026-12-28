// The text commands a computer sends over USB. They are described in README.md, "Commands".
#ifndef WB_LINK_H
#define WB_LINK_H

#include <stdbool.h>
#include <stddef.h>

bool link_ready(void);               // ready for another input character
void link_receive(char c);           // one character from the computer
void link_poll(void);                // call often: watches the running program
void link_reset(void);               // the computer connected or went away. Stops everything
size_t link_write(const char *data, size_t len);   // nonblocking, returns bytes accepted (possibly zero)

#endif
