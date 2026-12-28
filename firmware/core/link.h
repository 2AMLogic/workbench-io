// The text commands a computer sends over USB. They are described in README.md, "Commands".
#ifndef WB_LINK_H
#define WB_LINK_H

void link_receive(char c);           // one character from the computer
void link_poll(void);                // call often: watches the running program
void link_reset(void);               // the computer connected or went away. Stops everything
void link_send(const char *text);    // provided by the board: sends text to the computer

#endif
