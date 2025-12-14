import tkinter as tk
from tkinter.scrolledtext import ScrolledText

# ------------------ Jarvis Logic ------------------
def jarvis_reply(message: str) -> str:
    message = message.strip().lower()

    if not message:
        return "Say something at least."

    if message in ("hi", "hello", "hey"):
        return "Hello. What do you need?"

    if "your name" in message:
        return "People call me Jarvis. I tolerate it."

    if "who made you" in message:
        return "Some human with too much free time."

    if "bye" in message:
        return "Bye. Try not to break anything."

    # Default fallback
    return "I don't have an answer for that, but I can pretend I understood."

# ------------------ UI Functions ------------------
def send_message(event=None):
    user_text = entry.get().strip()
    if not user_text:
        return

    entry.delete(0, tk.END)

    chat_box.configure(state="normal")
    chat_box.insert(tk.END, "You: " + user_text + "\n")

    response = jarvis_reply(user_text)
    chat_box.insert(tk.END, "Jarvis: " + response + "\n\n")
    chat_box.see(tk.END)
    chat_box.configure(state="disabled")

# ------------------ Tkinter UI ------------------
root = tk.Tk()
root.title("Jarvis Chat")
root.geometry("500x400")

chat_box = ScrolledText(root, wrap=tk.WORD, state="disabled")
chat_box.pack(fill="both", expand=True, padx=10, pady=10)

entry = tk.Entry(root, font=("Arial", 12))
entry.pack(fill="x", padx=10, pady=(0, 10))
entry.bind("<Return>", send_message)

send_btn = tk.Button(root, text="Send", command=send_message)
send_btn.pack(pady=(0, 10))

# Start
root.mainloop()