import streamlit as st
import requests

API = "http://127.0.0.1:5000"

st.title("📚 Library Management System")

menu = st.sidebar.selectbox("Menu", 
    ["Add Book", "View Books", "Add Member", "Issue Book", "Return Book", "Fines"])

# ---------------- ADD BOOK ----------------
if menu == "Add Book":
    st.header("Add New Book")
    title = st.text_input("Title")
    author = st.text_input("Author")
    genre = st.text_input("Genre")
    year = st.text_input("Year")
    qty = st.number_input("Quantity", 1)

    if st.button("Add Book"):
        requests.post(f"{API}/add_book", json={
            "title": title,
            "author": author,
            "genre": genre,
            "year": year,
            "quantity": qty
        })
        st.success("Book Added")

# ---------------- VIEW BOOKS ----------------
elif menu == "View Books":
    st.header("Books in Library")
    data = requests.get(f"{API}/books").json()
    st.table(data)

# ---------------- ADD MEMBER ----------------
elif menu == "Add Member":
    st.header("Register Member")
    name = st.text_input("Name")
    email = st.text_input("Email")
    phone = st.text_input("Phone")

    if st.button("Register"):
        requests.post(f"{API}/add_member", json={
            "name": name,
            "email": email,
            "phone": phone
        })
        st.success("Member Registered")

# ---------------- ISSUE BOOK ----------------
elif menu == "Issue Book":
    st.header("Issue a Book")

    books = requests.get(f"{API}/books").json()
    members = requests.get(f"{API}/members").json()

    book_id = st.selectbox("Select Book", [b["book_id"] for b in books])
    member_id = st.selectbox("Select Member", [m["member_id"] for m in members])

    if st.button("Issue"):
        requests.post(f"{API}/issue_book", json={
            "book_id": book_id,
            "member_id": member_id
        })
        st.success("Book Issued")

# ---------------- RETURN BOOK ----------------
elif menu == "Return Book":
    st.header("Return Book")
    fines = requests.get(f"{API}/fines").json()

    issue_id = st.selectbox("Issue ID", [i["issue_id"] for i in fines])

    if st.button("Return"):
        requests.post(f"{API}/return_book", json={"issue_id": issue_id})
        st.success("Book Returned")

# ---------------- FINES ----------------
elif menu == "Fines":
    st.header("Fine Report")
    data = requests.get(f"{API}/fines").json()
    st.table(data)