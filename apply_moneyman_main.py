with open(r'C:\Users\Dell\MEUTON\main.py', 'r') as f:
    content = f.read()

old_block = '''                if self._handle_speak_command(user_input):
                    continue'''

new_block = '''                # ── MoneyMan activation/deactivation detection ───────────
                # Check for activation (works regardless of MoneyMan state)
                mm_response = self.moneyman.detect_activation(user_input)
                if mm_response:
                    print(f"[MEUTON]: {mm_response}")
                    self._speak(mm_response)
                    continue

                # If MoneyMan is active, check for deactivation first
                if self.moneyman.is_active:
                    mm_response = self.moneyman.detect_deactivation(user_input)
                    if mm_response:
                        print(f"[MEUTON]: {mm_response}")
                        self._speak(mm_response)
                        continue

                    # Route stock-market queries to MoneyMan
                    if self.moneyman.detect_stock_intent(user_input):
                        self._handle_moneyman_query(user_input)
                        continue

                # ── Normal MEUTON command handling ───────────────────────

                if self._handle_speak_command(user_input):
                    continue'''

if old_block in content:
    content = content.replace(old_block, new_block, 1)
    with open(r'C:\Users\Dell\MEUTON\main.py', 'w') as f:
        f.write(content)
    print("Edit applied successfully")
else:
    print("Block not found")
    idx = content.find('_handle_speak_command')
    if idx >= 0:
        print(repr(content[max(0,idx-100):idx+100]))