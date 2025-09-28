import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from tkcalendar import DateEntry
import sqlite3
import datetime

# ================== Helper ==================
def to_myanmar_num(num):
    mapping = str.maketrans("0123456789", "၀၁၂၃၄၅၆၇၈၉")
    return str(num).translate(mapping)

# ================== Database ==================
class Database:
    def __init__(self, db_name="expenses.db"):
        self.conn = sqlite3.connect(db_name)
        self.create_tables()

    def create_tables(self):
        cur = self.conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                password TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                date TEXT,
                description TEXT,
                amount REAL
            )
        """)
        self.conn.commit()

    def add_user(self, username, password):
        try:
            cur = self.conn.cursor()
            cur.execute("INSERT INTO users(username, password) VALUES (?, ?)", (username, password))
            self.conn.commit()
        except sqlite3.IntegrityError:
            pass

    def verify_user(self, username, password):
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM users WHERE username=? AND password=?", (username, password))
        row = cur.fetchone()
        return row[0] if row else None

    def add_expense(self, user_id, date, description, amount):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO expenses(user_id,date,description,amount) VALUES (?,?,?,?)",
                    (user_id, date, description, amount))
        self.conn.commit()

    def update_expense(self, exp_id, description, amount):
        cur = self.conn.cursor()
        cur.execute("UPDATE expenses SET description=?, amount=? WHERE id=?", (description, amount, exp_id))
        self.conn.commit()

    def delete_expense(self, exp_id):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM expenses WHERE id=?", (exp_id,))
        self.conn.commit()

    def get_expenses(self, user_id):
        cur = self.conn.cursor()
        cur.execute("SELECT id,date,description,amount FROM expenses WHERE user_id=? ORDER BY date ASC, id ASC", (user_id,))
        return cur.fetchall()

    def get_total(self, user_id):
        cur = self.conn.cursor()
        cur.execute("SELECT SUM(amount) FROM expenses WHERE user_id=?", (user_id,))
        total = cur.fetchone()[0]
        return total if total else 0

# ================== Login Window ==================
class LoginWindow:
    def __init__(self, root, db):
        self.root = root
        self.db = db
        self.root.title("Login")
        self.root.geometry("300x180")

        tk.Label(root, text="အသုံးပြုသူအမည်").pack(pady=5)
        self.username = tk.Entry(root)
        self.username.pack()

        tk.Label(root, text="လျှို့ဝှက်နံပါတ်").pack(pady=5)
        self.password = tk.Entry(root, show="*")
        self.password.pack()

        tk.Button(root, text="ဝင်မယ်", command=self.try_login).pack(pady=10)

        # default user
        self.db.add_user("admin", "1234")

    def try_login(self):
        u = self.username.get()
        p = self.password.get()
        user_id = self.db.verify_user(u, p)
        if user_id:
            self.root.destroy()
            main = tk.Tk()
            ExpenseApp(main, self.db, user_id)
            main.mainloop()
        else:
            messagebox.showerror("အမှား", "Username / Password မမှန်ပါ")

# ================== Expense Application ==================
class ExpenseApp:
    def __init__(self, root, db, user_id):
        self.root = root
        self.db = db
        self.user_id = user_id

        self.root.title("ငွေစာရင်းမှတ်တမ်း")
        self.root.geometry("750x500")

        self._build_ui()
        self.refresh()

    def _build_ui(self):
        top_frame = tk.Frame(self.root)
        top_frame.pack(pady=5)

        # Top Frame
        tk.Label(top_frame, text="နေ့စွဲ").grid(row=0, column=0, padx=5)
        self.date_entry = DateEntry(top_frame, width=12, background="darkblue", foreground="white", borderwidth=2)
        self.date_entry.set_date(datetime.date.today())
        self.date_entry.grid(row=0, column=1, padx=5)

        tk.Label(top_frame, text="အချိန်").grid(row=0, column=2, padx=5)
        self.time_entry = ttk.Combobox(top_frame, width=6, values=[f"{h:02d}:{m:02d}" for h in range(24) for m in (0,30)])
        self.time_entry.set(datetime.datetime.now().strftime("%H:%M"))
        self.time_entry.grid(row=0, column=3, padx=5)


        tk.Label(top_frame, text="အသုံးအကြောင်းအရာ").grid(row=0, column=2, padx=5)
        self.desc_entry = tk.Entry(top_frame, width=20)
        self.desc_entry.grid(row=0, column=3, padx=5)

        tk.Label(top_frame, text="ပမာဏ").grid(row=0, column=4, padx=5)
        self.amount_entry = tk.Entry(top_frame, width=10)
        self.amount_entry.grid(row=0, column=5, padx=5)

        tk.Button(top_frame, text="အသစ်ထည့်မယ်", command=self.new_entry).grid(row=0, column=6, padx=5)
        tk.Button(top_frame, text="ဖျက်မယ်", command=self.delete_entry).grid(row=0, column=7, padx=5)

        # Treeview
        self.tree = ttk.Treeview(self.root, columns=("id","date","desc","amount"), show="headings")
        self.tree.heading("date", text="နေ့စွဲ")
        self.tree.heading("desc", text="အသုံးအကြောင်းအရာ")
        self.tree.heading("amount", text="ပမာဏ")
        self.tree.column("id", width=0, stretch=False)  # hidden id
        self.tree.pack(fill=tk.BOTH, expand=True, pady=5)

        # Bind double-click to Edit
        self.tree.bind("<Double-1>", self.on_double_click)

        # Total & Notice
        self.total_var = tk.StringVar()
        tk.Label(self.root, textvariable=self.total_var, font=("Arial", 14)).pack(pady=2)

        self.notice_var = tk.StringVar()
        tk.Label(self.root, textvariable=self.notice_var, fg="blue", font=("Arial", 11, "italic")).pack(pady=2)


    def show_menu(self, event):
        selected = self.tree.identify_row(event.y)
        if selected:
            self.tree.selection_set(selected)
            self.menu.post(event.x_root, event.y_root)

    # ------------------- Entry Functions -------------------
    def new_entry(self):
        dt_str = f"{self.date_entry.get_date().strftime('%d/%m/%y')} {self.time_entry.get()}"

        desc = self.desc_entry.get()
        amount = self.amount_entry.get()
        try:
            amt = float(amount)
            self.db.add_expense(self.user_id, dt_str, desc, amt)
            self.refresh()
            self.desc_entry.delete(0, tk.END)
            self.amount_entry.delete(0, tk.END)
            self.notice_var.set(f"{to_myanmar_num(int(amt))} ကျပ် အသစ်ထည့်ပြီးပါပြီ ✔")
        except ValueError:
            messagebox.showerror("အမှား", "ပမာဏမှန်မှန်ရေးပါ")

    def on_double_click(self, event):
        selected = self.tree.selection()
        if not selected:
            return
        item = self.tree.item(selected)
        exp_id, date, desc, amount = item["values"]
        if exp_id == "":  # skip total/separator rows
            return

        # Myanmar digits to English
        try:
            amount_en = int(str(amount).translate(str.maketrans("၀၁၂၃၄၅၆၇၈၉","0123456789")))
        except:
            amount_en = amount

        new_desc = simpledialog.askstring("ပြင်မယ်", "အသုံးအကြောင်းအရာ:", initialvalue=desc)
        new_amount = simpledialog.askstring("ပြင်မယ်", "ပမာဏ:", initialvalue=amount_en)
        if new_desc and new_amount:
            try:
                amt = float(new_amount)
                self.db.update_expense(exp_id, new_desc, amt)
                self.refresh()
                self.notice_var.set(f"{to_myanmar_num(int(amt))} ကျပ် ပြင်ပြီးပါပြီ ✔")
            except ValueError:
                messagebox.showerror("အမှား", "ပမာဏမှန်မှန်ရေးပါ")


    def edit_entry(self):
        selected = self.tree.selection()
        if not selected:
            return
        item = self.tree.item(selected)
        exp_id, date, desc, amount = item["values"]
        # Myanmar digits to English
        try:
            amount_en = int(str(amount).translate(str.maketrans("၀၁၂၃၄၅၆၇၈၉","0123456789")))
        except:
            amount_en = amount

        new_desc = simpledialog.askstring("ပြင်မယ်", "အသုံးအကြောင်းအရာ:", initialvalue=desc)
        new_amount = simpledialog.askstring("ပြင်မယ်", "ပမာဏ:", initialvalue=amount_en)
        if new_desc and new_amount:
            try:
                amt = float(new_amount)
                self.db.update_expense(exp_id, new_desc, amt)
                self.refresh()
                self.notice_var.set(f"{to_myanmar_num(int(amt))} ကျပ် ပြင်ပြီးပါပြီ ✔")
            except ValueError:
                messagebox.showerror("အမှား", "ပမာဏမှန်မှန်ရေးပါ")

    def delete_entry(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("အမှား", "ဖျက်လိုသည့် row ရွေးပါ")
            return
        item = self.tree.item(selected)
        exp_id = item["values"][0]
        if exp_id == "":
            messagebox.showwarning("အမှား", "စုစုပေါင်း / separator row မဖျက်နိုင်ပါ")
            return
        self.db.delete_expense(exp_id)
        self.refresh()
        self.notice_var.set("ဖျက်ပြီးပါပြီ ✔")

    # ------------------- Refresh Function -------------------
    def refresh(self):
        for row in self.tree.get_children():
            self.tree.delete(row)

        expenses = self.db.get_expenses(self.user_id)
        prev_date = None
        daily_total = 0

        for exp_id, date, desc, amount in expenses:
            # date ကို display format ပြောင်း
            try:
                d = datetime.datetime.strptime(date, "%Y-%m-%d %H:%M").strftime("%d/%m/%y %H:%M")
            except:
                d = date

            amt_myan = to_myanmar_num(int(amount))

            # Daily total / separator logic အရ
            if prev_date and prev_date != d.split()[0]:  # only date compare
                self.tree.insert("", tk.END, values=("", f"စုစုပေါင်း {to_myanmar_num(daily_total)} ကျပ်", "", ""))
                self.tree.insert("", tk.END, values=("", "--------", "--------", ""))
                daily_total = 0

            self.tree.insert("", tk.END, values=(exp_id, d, desc, amt_myan))
            daily_total += int(amount)
            prev_date = d.split()[0]


        if prev_date:
            self.tree.insert("", tk.END, values=("", f"စုစုပေါင်း {to_myanmar_num(daily_total)} ကျပ်", "", ""))

        total = self.db.get_total(self.user_id)
        self.total_var.set(f"စုစုပေါင်း: {to_myanmar_num(int(total))} ကျပ်")

# ================== Run App ==================
if __name__ == "__main__":
    root = tk.Tk()
    db = Database()
    LoginWindow(root, db)
    root.mainloop()
