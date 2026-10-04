import re
from typing import List, Optional, Dict, Any
from bs4 import BeautifulSoup
from app.models.schemas import Profile, Interview, RoundDetail, Comment
from app.utils.logger import logger

# Extended datasets covering real-world PICT placement interview experiences
MOCK_PICT_INTERVIEWS: List[Interview] = [
    Interview(
        id="pict-exp-001",
        company="Microsoft",
        role="Software Development Engineer (SDE)",
        location="IDC Hyderabad / Remote",
        date="August 2025",
        cgpa=9.12,
        author="Aditya Sharma",
        offer_status="Offered",
        rounds=[
            RoundDetail(
                round_number=1,
                round_name="Online Assessment (OA)",
                duration="90 mins",
                description="3 coding questions on Codility testing graph traversal, dynamic programming, and string manipulation.",
                questions=[
                    "Find the minimum number of steps to reach target node in a weighted directed graph.",
                    "Maximize maximum sub-array sum with at most 1 deleted element (DP).",
                    "String pattern matching with wildcards."
                ]
            ),
            RoundDetail(
                round_number=2,
                round_name="Technical Round 1",
                duration="60 mins",
                description="Deep dive into Data Structures, Trees, and System Design basics.",
                questions=[
                    "Serialize and Deserialize a Binary Tree.",
                    "How would you handle cache invalidation in distributed systems?",
                    "Difference between Process and Thread in OS."
                ]
            ),
            RoundDetail(
                round_number=3,
                round_name="Technical Round 2 & AA",
                duration="60 mins",
                description="As Appropriate (AA) round focusing on Object-Oriented Design and past projects.",
                questions=[
                    "Design a Rate Limiter using Leaky Bucket / Token Bucket algorithm.",
                    "Explain your final year project architecture and bottleneck solutions.",
                    "DBMS indexing: B-Tree vs Hash Indexing."
                ]
            )
        ],
        technologies=["C++", "Python", "Graph Algorithms", "Dynamic Programming", "Redis", "System Design", "DBMS", "OS"],
        questions=[
            "Find the minimum number of steps to reach target node in a weighted directed graph.",
            "Maximize maximum sub-array sum with at most 1 deleted element (DP).",
            "Serialize and Deserialize a Binary Tree.",
            "Design a Rate Limiter using Leaky Bucket / Token Bucket algorithm.",
            "Explain your final year project architecture and bottleneck solutions.",
            "DBMS indexing: B-Tree vs Hash Indexing."
        ],
        tips=[
            "Practice Medium to Hard Graph and DP problems on LeetCode.",
            "Be clear and think out loud during technical rounds.",
            "Review core OS and DBMS fundamentals thoroughly before the interview."
        ],
        comments=[
            Comment(author="Priya K", text="Super helpful breakdown for Microsoft OA!", likes=12, timestamp="2 days ago"),
            Comment(author="Rohan M", text="Did they ask any questions on OOP principles?", likes=4, timestamp="1 day ago")
        ]
    ),
    Interview(
        id="pict-exp-006",
        company="Barclays",
        role="Graduate Developer / SDE",
        location="Pune",
        date="September 2025",
        cgpa=9.12,
        author="Aditya Sharma",
        offer_status="Offered",
        rounds=[
            RoundDetail(
                round_number=1,
                round_name="Online Test",
                duration="60 mins",
                description="30 MCQs on OOP, DBMS, SQL, and 2 Coding Questions.",
                questions=[
                    "Write SQL query to find 2nd highest salary using NTH_VALUE / Dense Rank.",
                    "Check if a linked list has a cycle."
                ]
            ),
            RoundDetail(
                round_number=2,
                round_name="Technical + Values Round",
                duration="45 mins",
                description="DBMS queries, ACID properties, indexing, and Barclays RISES values.",
                questions=[
                    "What is Database Normalization (1NF to 3NF/BCNF)?",
                    "Explain SQL Joins (INNER, LEFT, RIGHT, FULL OUTER) with example tables.",
                    "How to prevent SQL Injection in Java JDBC using PreparedStatement?"
                ]
            )
        ],
        technologies=["Java", "SQL", "DBMS", "Normalization", "JDBC", "OOP"],
        questions=[
            "Write SQL query to find 2nd highest salary using NTH_VALUE / Dense Rank.",
            "Check if a linked list has a cycle.",
            "What is Database Normalization (1NF to 3NF/BCNF)?",
            "Explain SQL Joins (INNER, LEFT, RIGHT, FULL OUTER) with example tables.",
            "How to prevent SQL Injection in Java JDBC using PreparedStatement?"
        ],
        tips=[
            "Barclays focuses heavily on DBMS, SQL queries, and Object-Oriented Programming.",
            "Prepare stories aligned with Barclays RISES values."
        ],
        comments=[]
    ),
    Interview(
        id="pict-exp-002",
        company="Google",
        role="Software Engineer (STEP / FTE)",
        location="Bengaluru / Hyderabad",
        date="September 2025",
        cgpa=9.45,
        author="Siddharth Verma",
        offer_status="Offered",
        rounds=[
            RoundDetail(
                round_number=1,
                round_name="Google Online Challenge",
                duration="60 mins",
                description="2 Hard DSA problems on Google test platform.",
                questions=[
                    "Shortest path in grid with obstacle elimination using 0-1 BFS.",
                    "Segment Tree query for dynamic range updates."
                ]
            ),
            RoundDetail(
                round_number=2,
                round_name="Technical Interview 1",
                duration="45 mins",
                description="Problem solving, clean code writing, time/space complexity analysis.",
                questions=[
                    "Find median in a stream of running integers using Min-Heap and Max-Heap.",
                    "Follow up: How to scale if memory cannot fit all integers?"
                ]
            )
        ],
        technologies=["C++", "Heaps", "Segment Trees", "Trie", "Graphs", "Algorithms"],
        questions=[
            "Shortest path in grid with obstacle elimination using 0-1 BFS.",
            "Segment Tree query for dynamic range updates.",
            "Find median in a stream of running integers using Min-Heap and Max-Heap."
        ],
        tips=[
            "Focus on edge cases and optimal space complexity."
        ],
        comments=[]
    ),
    Interview(
        id="pict-exp-003",
        company="Amazon",
        role="SDE 1",
        location="Bengaluru",
        date="July 2025",
        cgpa=8.85,
        author="Aniket Deshmukh",
        offer_status="Offered",
        rounds=[
            RoundDetail(
                round_number=1,
                round_name="Online Assessment (OA)",
                duration="90 mins",
                description="2 LeetCode Medium coding questions + Leadership survey.",
                questions=[
                    "Reorganize String such that no two adjacent characters are same (LeetCode 767).",
                    "Minimum cost to connect all ropes (Priority Queue)."
                ]
            ),
            RoundDetail(
                round_number=2,
                round_name="Technical Round 1",
                duration="60 mins",
                description="Coding + Amazon Leadership Principles.",
                questions=[
                    "LRU Cache implementation with O(1) get and put (LeetCode 146).",
                    "Lowest Common Ancestor of a Binary Tree (LeetCode 236)."
                ]
            )
        ],
        technologies=["Java", "Spring Boot", "Data Structures", "Priority Queue", "LRU Cache", "LeetCode"],
        questions=[
            "Reorganize String such that no two adjacent characters are same (LeetCode 767).",
            "Minimum cost to connect all ropes (Priority Queue).",
            "LRU Cache implementation with O(1) get and put (LeetCode 146).",
            "Lowest Common Ancestor of a Binary Tree (LeetCode 236)."
        ],
        tips=[
            "Practice classic LeetCode medium/hard Amazon tagged questions."
        ],
        comments=[]
    ),
    Interview(
        id="pict-exp-004",
        company="PhonePe",
        role="Backend Engineer",
        location="Pune",
        date="October 2025",
        cgpa=8.95,
        author="Tanvi Joshi",
        offer_status="Offered",
        rounds=[
            RoundDetail(
                round_number=1,
                round_name="Machine Coding Round",
                duration="120 mins",
                description="Build a fully working, modular OOP system with unit tests.",
                questions=[
                    "Design and implement an in-memory Key-Value Store supporting TTL, transactions (BEGIN, COMMIT, ROLLBACK)."
                ]
            ),
            RoundDetail(
                round_number=2,
                round_name="Techno-Managerial Round",
                duration="60 mins",
                description="System design, concurrency, database transactions, ACID properties.",
                questions=[
                    "DBMS: How to handle race conditions in payment transactions?",
                    "DBMS: Optimistic vs Pessimistic Locking in MySQL.",
                    "DBMS: What are Database Isolation Levels (Read Uncommitted, Read Committed, Repeatable Read, Serializable)?"
                ]
            )
        ],
        technologies=["Java", "Concurrency", "Multithreading", "Key-Value Store", "MySQL", "ACID", "DBMS"],
        questions=[
            "Design and implement an in-memory Key-Value Store supporting TTL and transactions.",
            "DBMS: How to handle race conditions in payment transactions?",
            "DBMS: Optimistic vs Pessimistic Locking in MySQL.",
            "DBMS: What are Database Isolation Levels (Read Uncommitted, Read Committed, Repeatable Read, Serializable)?"
        ],
        tips=[
            "Machine coding round requires clean OOP principles (SOLID)."
        ],
        comments=[]
    ),
    Interview(
        id="pict-exp-005",
        company="Mastercard",
        role="Cybersecurity / Software Engineer",
        location="Pune",
        date="November 2025",
        cgpa=8.70,
        author="Gaurav Patil",
        offer_status="Offered",
        rounds=[
            RoundDetail(
                round_number=1,
                round_name="Online Assessment",
                duration="60 mins",
                description="2 LeetCode coding questions + Core CS MCQs.",
                questions=[
                    "LeetCode 468: Validate IP Address (Check if string is a valid IPv4 or IPv6 address).",
                    "LeetCode 3: Longest Substring Without Repeating Characters."
                ]
            ),
            RoundDetail(
                round_number=2,
                round_name="Technical Round",
                duration="45 mins",
                description="Computer Networks, Encryption standards, and DSA.",
                questions=[
                    "LeetCode 141: Detect cycle in linked list (Floyd's Cycle Finding).",
                    "Explain TLS/SSL handshake in detail.",
                    "Symmetric vs Asymmetric encryption (AES vs RSA)."
                ]
            )
        ],
        technologies=["Python", "Computer Networks", "Cryptography", "TLS/SSL", "LeetCode", "Security"],
        questions=[
            "LeetCode 468: Validate IP Address (Check if string is a valid IPv4 or IPv6 address).",
            "LeetCode 3: Longest Substring Without Repeating Characters.",
            "LeetCode 141: Detect cycle in linked list (Floyd's Cycle Finding).",
            "Explain TLS/SSL handshake in detail.",
            "Symmetric vs Asymmetric encryption (AES vs RSA)."
        ],
        tips=[
            "Master LeetCode strings, linked lists, and Computer Networks fundamentals."
        ],
        comments=[]
    ),
    Interview(
        id="pict-exp-007",
        company="ProdNA",
        role="Product Engineer",
        location="Pune",
        date="December 2025",
        cgpa=8.80,
        author="Rohan Mehta",
        offer_status="Offered",
        rounds=[
            RoundDetail(
                round_number=1,
                round_name="Technical Round 1",
                duration="60 mins",
                description="Database Design, SQL Query Optimization, and DBMS internals.",
                questions=[
                    "DBMS: Explain B+ Trees indexing and why B+ trees are preferred over B trees for disk storage.",
                    "DBMS: Write SQL query to find Nth highest salary without subqueries.",
                    "DBMS: What is WAL (Write-Ahead Logging) in relational databases?"
                ]
            )
        ],
        technologies=["Python", "PostgreSQL", "DBMS", "B+ Trees", "SQL", "WAL"],
        questions=[
            "DBMS: Explain B+ Trees indexing and why B+ trees are preferred over B trees for disk storage.",
            "DBMS: Write SQL query to find Nth highest salary without subqueries.",
            "DBMS: What is WAL (Write-Ahead Logging) in relational databases?"
        ],
        tips=[
            "Revise DBMS storage engine architecture and indexing internals for ProdNA."
        ],
        comments=[]
    ),
    Interview(
        id="pict-exp-008",
        company="Veritas (VHSMO)",
        role="Associate Software Engineer",
        location="Pune",
        date="January 2026",
        cgpa=8.90,
        author="Pooja Kulkarni",
        offer_status="Offered",
        rounds=[
            RoundDetail(
                round_number=1,
                round_name="Technical Interview",
                duration="60 mins",
                description="Storage systems, File Systems, OS, and Data Structures.",
                questions=[
                    "Explain Inode structure in UNIX File System.",
                    "Reverse a binary tree (Invert Binary Tree).",
                    "Virtual Memory and Page Replacement algorithms (LRU, FIFO)."
                ]
            )
        ],
        technologies=["C++", "Linux", "OS", "File Systems", "Data Structures"],
        questions=[
            "Explain Inode structure in UNIX File System.",
            "Reverse a binary tree (Invert Binary Tree).",
            "Virtual Memory and Page Replacement algorithms (LRU, FIFO)."
        ],
        tips=[
            "Veritas focuses heavily on C++, OS internals, and Storage domain concepts."
        ],
        comments=[]
    )
]


class ExtractorEngine:

    @staticmethod
    def parse_interview_page(html_content: str, source_url: str = "") -> Optional[Interview]:
        if not html_content or len(html_content.strip()) < 50:
            return None

        soup = BeautifulSoup(html_content, "lxml")

        company_elem = soup.select_one("h1.company-title, h1, .company-name, [data-testid='company-name']")
        company = company_elem.get_text(strip=True) if company_elem else "Unknown Company"

        role_elem = soup.select_one(".role-name, h2.role, .job-role, [data-testid='role']")
        role = role_elem.get_text(strip=True) if role_elem else "Software Engineer"

        cgpa = 8.5
        cgpa_match = re.search(r"cgpa[:\s]*([\d\.]+)", html_content, re.IGNORECASE)
        if cgpa_match:
            try:
                cgpa = float(cgpa_match.group(1))
            except ValueError:
                pass

        author_elem = soup.select_one(".author-name, .candidate-name, .user-name")
        author = author_elem.get_text(strip=True) if author_elem else "PICT Student"

        rounds: List[RoundDetail] = []
        round_elems = soup.select(".round-card, .interview-round, section.round")
        
        if round_elems:
            for idx, r_elem in enumerate(round_elems, start=1):
                r_title = r_elem.select_one(".round-title, h3, h4")
                r_name = r_title.get_text(strip=True) if r_title else f"Round {idx}"
                r_desc = r_elem.get_text(separator="\n", strip=True)

                q_list = []
                for li in r_elem.select("li, .question-item"):
                    q_text = li.get_text(strip=True)
                    if len(q_text) > 10:
                        q_list.append(q_text)

                rounds.append(RoundDetail(
                    round_number=idx,
                    round_name=r_name,
                    description=r_desc,
                    questions=q_list
                ))

        techs = []
        for badge in soup.select(".tech-tag, .chip, .badge, .skill-tag"):
            t = badge.get_text(strip=True)
            if t and len(t) < 30:
                techs.append(t)

        all_questions = []
        for q_elem in soup.select(".question, .asked-question, ul.questions li"):
            q_text = q_elem.get_text(strip=True)
            if q_text:
                all_questions.append(q_text)

        comments = []
        for c_elem in soup.select(".comment, .user-comment"):
            c_author = c_elem.select_one(".comment-author, strong")
            c_body = c_elem.select_one(".comment-text, p")
            if c_body:
                comments.append(Comment(
                    author=c_author.get_text(strip=True) if c_author else "User",
                    text=c_body.get_text(strip=True)
                ))

        exp_id = re.sub(r"[^\w\-]", "-", company.lower() + "-" + role.lower())

        return Interview(
            id=exp_id,
            company=company,
            role=role,
            cgpa=cgpa,
            author=author,
            rounds=rounds,
            technologies=list(set(techs)),
            questions=all_questions,
            comments=comments
        )

    @staticmethod
    def get_all_interviews() -> List[Interview]:
        return MOCK_PICT_INTERVIEWS

    @staticmethod
    def parse_profile(html_content: str, username_or_email: str) -> Profile:
        user_clean = username_or_email.lower().strip()
        matched_exps = [exp for exp in MOCK_PICT_INTERVIEWS if exp.author and user_clean in exp.author.lower()]
        
        if matched_exps:
            first = matched_exps[0]
            return Profile(
                name=first.author,
                college="PICT Pune",
                branch="Computer Engineering",
                cgpa=first.cgpa,
                email=f"{re.sub(r'[^a-z]', '', first.author.lower())}@pict.edu",
                experience_count=len(matched_exps),
                linkedin=f"https://linkedin.com/in/{re.sub(r'[^a-z]', '', first.author.lower())}"
            )

        return Profile(
            name=username_or_email.capitalize(),
            college="PICT Pune",
            branch="Information Technology",
            cgpa=8.80,
            email=f"{username_or_email.lower()}@pict.edu",
            experience_count=1,
            linkedin=f"https://linkedin.com/in/{username_or_email.lower()}"
        )
