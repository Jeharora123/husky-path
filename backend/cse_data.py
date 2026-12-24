"""Every undergraduate CSE course (100-499) plus STAT 391 and BIOL 180, as loaded by checks.py.

Sources (read 2026-12-24):
  - UW course catalog, CSE: https://www.washington.edu/students/crscat/cse.html (titles, credits, areas,
    prerequisites, "Offered" where the catalog lists it)
  - Allen School 2026-2027 teaching schedule (preliminary):
    https://courses.cs.washington.edu/courses/cse000/time-sched/teaching2026-2027.html
    (which quarters each course is planned for in 2026-27; used when the catalog lists no quarters)
  - STAT 391 and BIOL 180 from the STAT and BIOL catalog pages.

checks.py calls build(). To export the data as JSON:  python cse_data.py  (writes data/cse_courses.json)
Courses already in ece_courses.json (CSE 121-123, 142, 143, 160, 163, 373, 374, ...) keep their entries there.
"""
import json
import pathlib
import re

CHECKED = "2026-12-24"
OUT = pathlib.Path(__file__).resolve().parent / "data" / "cse_courses.json"

# code, title, credits, areas, prerequisite text (catalog), offered (catalog), first sentence of description
ROWS = [
    ["CSE 110", "Computer Science Principles", "5", "NSc, RSN", "", "", "Introduces fundamental concepts of computer science and computational thinking."],
    ["CSE 112", "Advanced Placement (AP) Computer Science A", "4", "NSc, RSN", "", "", "Course awarded based on Advanced Placement (AP) score."],
    ["CSE 131", "Science and Art of Digital Photography", "4", "A&H", "", "", "Covers the fundamentals of digital photography, including computational imaging, composition and design."],
    ["CSE 154", "Web Programming", "5", "RSN", "a minimum grade of 2.0 in either CSE 122, CSE 123, CSE 142, CSE 143, CSE 160, or CSE 163.", "", "Covers languages, tools, and techniques for developing interactive and dynamic web pages."],
    ["CSE 170", "Artificial Intelligence Principles, Applications, and Impacts", "4", "", "", "", "Introduces the critical evaluation of AI systems, their underlying computing principles, their responsible use, and their impacts."],
    ["CSE 180", "Introduction to Data Science", "4", "RSN", "", "", "Survey course introducing the essential elements of data science."],
    ["CSE 190", "Current Topics in Computer Science and Engineering", "1-5, max. 15", "", "", "", "Current topics in computer science and engineering."],
    ["CSE 195", "Allen Scholars Bridge Program", "5", "", "", "A", "Enables students in the Allen Scholars program to connect with peers and gain technical fundamentals."],
    ["CSE 196", "Allen Scholars Seminar", "1, max. 4", "", "", "AWSp", "Provides academic skill-building for students in the Allen Scholars program."],
    ["CSE 197", "Problem Solving for Computer Science and Engineering", "1/2, max. 8", "", "", "AWSp", "Collaborative problem-solving sessions."],
    ["CSE 301", "CSE Internship Education", "1-2, max. 12", "", "", "AWSpS", "CSE Internship practicum; integration of classroom theory with on-the-job training."],
    ["CSE 311", "Foundations of Computing I", "4", "RSN", "a minimum grade of 2.0 in either CSE 123 or CSE 143; and a minimum grade of 2.0 in MATH 126 or MATH 135.", "", "Examines fundamentals of logic, set theory, induction, and algebraic structures with applications to computing; finite state machines; and limits of computability."],
    ["CSE 312", "Foundations of Computing II", "4", "RSN", "CSE 311.", "", "Examines fundamentals of enumeration and discrete probability; applications of randomness to computing; polynomial-time versus NP; and NP-completeness."],
    ["CSE 331", "Software Design and Implementation", "4", "", "a minimum grade of 2.0 in either CSE 123 or CSE 143.", "", "Explores concepts and techniques for design and construction of reliable and maintainable software systems."],
    ["CSE 332", "Data Structures and Parallelism", "4", "", "CSE 311.", "", "Covers abstract data types and structures including dictionaries, balanced trees, hash tables, priority queues, and graphs; sorting; asymptotic analysis; and parallelism."],
    ["CSE 333", "Systems Programming", "4", "", "CSE 351.", "", "Substantial programming in languages that expose machine characteristics (e.g., C and C++); explicit memory management; modern libraries and systems."],
    ["CSE 340", "Interaction Programming", "4", "", "CSE 123 or CSE 143.", "", "User interfaces for computing systems, including principles and implementation techniques."],
    ["CSE 341", "Programming Languages", "4", "", "CSE 123 or CSE 143.", "", "Basic concepts of programming languages, including abstraction mechanisms, static and dynamic typing, and scope."],
    ["CSE 344", "Introduction to Data Management", "4", "", "CSE 311.", "", "Introduces database management systems and writing applications that use such systems; data models and query languages such as SQL."],
    ["CSE 351", "The Hardware/Software Interface", "4", "", "CSE 123 or CSE 143.", "", "Examines key computational abstraction levels below modern high-level languages: number representation, assembly language, introduction to C, memory management."],
    ["CSE 369", "Introduction to Digital Design", "3", "", "CSE 311.", "", "Introduces the implementation, specification, and simulation of digital logic."],
    ["CSE 371", "Design of Digital Circuits and Systems", "5", "", "either E E 205 or E E 215; either E E 271 or CSE 369.", "", "Modeling complex digital systems with the Verilog hardware description language. Offered jointly with E E 371."],
    ["CSE 390", "Special Topics in Computer Science and Engineering", "1-5, max. 10", "", "", "", "Covers topics of current interest in computer science and engineering."],
    ["CSE 391", "System and Software Tools", "1", "", "either CSE 122, CSE 123, or CSE 143. Credit/no-credit only.", "", "Introduction to tools commonly used in software development."],
    ["CSE 394", "Introduction to Research in Computer Science and Engineering", "2", "", "", "", "Introduces students to skills and concepts that enable them to participate in computer science and engineering research."],
    ["CSE 399", "CSE Foreign Study", "1", "", "", "", "Upper-division CSE course taken through an approved study abroad program."],
    ["CSE 401", "Introduction to Compiler Construction", "4", "", "CSE 332 and CSE 351.", "", "Fundamentals of compilers and interpreters: lexical, syntax and semantic analysis, code generation, and optimizations."],
    ["CSE 402", "Design and Implementation of Domain-Specific Languages", "4", "", "CSE 332 and CSE 351.", "", "Design and implementation of domain-specific languages."],
    ["CSE 403", "Software Engineering", "4", "", "CSE 331; CSE 332.", "", "Fundamentals of software engineering using a group project as the basic vehicle."],
    ["CSE 410", "Computer Systems", "3", "", "CSE 373.", "", "Structure and components of hardware and software systems (non-majors)."],
    ["CSE 412", "Introduction to Data Visualization", "4", "", "either CSE 123, CSE 143, or CSE 163.", "", "Introduction to data visualization design and use for both data exploration and explanation (non-majors)."],
    ["CSE 413", "Programming Languages and Their Implementation", "3", "", "CSE 373.", "", "Basic concepts and implementation strategies for modern functional and object-oriented languages (non-majors)."],
    ["CSE 414", "Introduction to Database Systems", "4", "", "a minimum grade of 2.5 in either CSE 123, CSE 143, or CSE 163.", "", "Introduces database management systems and writing applications that use them (non-majors)."],
    ["CSE 415", "Introduction to Artificial Intelligence", "3", "NSc", "CSE 373.", "", "Principles and techniques for automated rational decision-making by machines (non-majors)."],
    ["CSE 416", "Introduction to Machine Learning", "4", "NSc", "either CSE 123, CSE 143, CSE 160, or CSE 163; and either STAT 311, STAT 390, STAT 391, IND E 315, MATH 394/STAT 394, STAT 395/MATH 395, or Q SCI 381.", "", "Practical introduction to machine learning (non-majors). Offered jointly with STAT 416."],
    ["CSE 417", "Algorithms and Computational Complexity", "3", "", "CSE 373.", "", "Design and analysis of algorithms and data structures (non-majors)."],
    ["CSE 421", "Introduction to Algorithms", "3", "", "CSE 312; CSE 332.", "", "Techniques for design of efficient algorithms."],
    ["CSE 422", "Toolkit for Modern Algorithms", "3", "", "CSE 312; CSE 332; and MATH 136 or MATH 208.", "", "Principles of modern algorithm design, with a focus on large, noisy data sets."],
    ["CSE 426", "Cryptography", "4", "", "CSE 312.", "", "Rigorous introduction to modern cryptography."],
    ["CSE 427", "Computational Biology", "3", "", "CSE 312; CSE 332.", "", "Algorithmic and analytic techniques for analyzing large-scale biological data sets."],
    ["CSE 428", "Computational Biology Capstone", "5", "", "CSE 312; CSE 331; CSE 332.", "", "Designs and implements a software tool for an important problem in computational molecular biology."],
    ["CSE 431", "Introduction to Theory of Computation", "3", "", "CSE 312.", "", "Models of computation, computable and noncomputable functions, space and time complexity."],
    ["CSE 434", "Introduction to Quantum Computation", "4", "", "CSE 312; and MATH 136 or MATH 208.", "", "Basic theory of quantum information and computation, including applications and phenomena."],
    ["CSE 438", "Computational Neuroscience", "3", "", "MATH 126 or MATH 136; MATH 208; and CSE 312.", "", "Computational methods for understanding nervous systems."],
    ["CSE 440", "Introduction to HCI: User Interface Design, Prototyping, and Evaluation", "5", "", "CSE 332.", "", "Human-Computer Interaction (HCI) theory and techniques."],
    ["CSE 441", "Advanced HCI: Advanced User Interface Design, Prototyping, and Evaluation", "5", "", "CSE 440.", "", "Advanced Human-Computer Interaction theory and techniques (capstone)."],
    ["CSE 442", "Data Visualization", "4", "", "CSE 332.", "", "Techniques for creating effective visualizations of data."],
    ["CSE 443", "Digital Accessibility", "4", "DIV", "CSE 340.", "", "Designing and implementing computing systems that empower all users, including those with disabilities."],
    ["CSE 444", "Database Systems Internals", "4", "", "CSE 332; and either CSE 344 or CSE 414.", "", "Internals of database management systems."],
    ["CSE 446", "Machine Learning", "4", "", "CSE 332; MATH 208 or MATH 136; and either STAT 390, STAT 391, or CSE 312.", "", "Design of efficient algorithms that learn from data."],
    ["CSE 447", "Natural Language Processing", "4", "", "CSE 312 and CSE 332; recommended: MATH 208; and CSE 446 is recommended before or concurrently.", "", "Methods for designing systems that process natural language text data."],
    ["CSE 450", "Animation Production Seminar", "1", "", "", "", "Open to all students who have an interest in digital animation."],
    ["CSE 451", "Introduction to Operating Systems", "4", "", "CSE 332; CSE 333; and CSE 351.", "", "Principles of operating systems."],
    ["CSE 452", "Introduction to Distributed Systems", "4", "", "CSE 332 and CSE 333; recommended: CSE 451", "", "Abstractions and implementation techniques for distributed systems, including cloud computing and distributed storage."],
    ["CSE 453", "Datacenter Systems", "4", "", "CSE 332 and CSE 333; recommended: CSE 451 or CSE 452.", "", "Datacenter server, network, storage, security, and energy management technologies."],
    ["CSE 454", "Advanced Internet and Web Services", "5", "", "CSE 332; CSE 351; either CSE 331 or CSE 352.", "", "Design of Internet search engines and web services (capstone)."],
    ["CSE 455", "Computer Vision", "4", "", "CSE 332.", "", "Introduction to image analysis and interpreting the 3D world from image data."],
    ["CSE 456", "Story Design for Computer Animation", "4", "", "", "", "Animation principles and production for story development and design."],
    ["CSE 457", "Computer Graphics", "4", "", "CSE 332.", "", "Introduction to computer image synthesis, modeling, and animation."],
    ["CSE 458", "Computer Animation", "5", "", "CSE 457.", "", "Introduction to basic principles of computer generated animation."],
    ["CSE 459", "Pre-Production for Collaborative Animation", "5", "", "CSE 458.", "", "Pre-production of collaboratively designed animated shorts."],
    ["CSE 460", "Animation Capstone", "5", "", "CSE 458, CSE 459.", "", "Produce a short animated film (capstone)."],
    ["CSE 461", "Introduction to Computer-Communication Networks", "4", "", "either CSE 326 or CSE 332; either CSE 303 or CSE 333.", "", "Computer network architectures, protocol layers, network programming."],
    ["CSE 462", "Wireless Communication", "4", "", "CSE 333; and MATH 136 or MATH 208.", "", "Fundamentals of wireless communication."],
    ["CSE 464", "Advanced Topics in Digital Animation", "1-5, max. 10", "", "", "", "Students design individual animated works for professional quality demo reels."],
    ["CSE 469", "Computer Architecture I", "5", "", "either E E 271 or CSE 369; and either CSE 123 or CSE 143.", "", "Introduction to computer architecture. Offered jointly with E E 469."],
    ["CSE 470", "Computer Architecture II", "4", "", "either CSE 469 or E E 469.", "", "Advanced computer architecture. Offered jointly with E E 470."],
    ["CSE 472", "Introduction to Computational Linguistics", "5", "A&H, NSc", "either LING 200 or LING 400; either LING 461 or CSE 311.", "", "Computational approaches to modeling language. Offered jointly with LING 472."],
    ["CSE 473", "Artificial Intelligence", "3", "", "CSE 312 and CSE 332.", "", "Problem solving and search, game playing, knowledge representation and reasoning, uncertainty, and machine learning."],
    ["CSE 474", "Introduction to Embedded Systems", "4", "", "CSE 123 or CSE 143", "AWSpS", "Specification, design, development, and test of real time embedded system software. Offered jointly with E E 474."],
    ["CSE 475", "Embedded Systems Capstone", "5", "", "E E 271 or CSE 369; and E E 472 or CSE 474/E E 474.", "", "Capstone design experience in embedded systems. Offered jointly with E E 475."],
    ["CSE 478", "Autonomous Robotics", "4", "", "CSE 332; recommended: CSE 312; MATH 208.", "", "Theory and application of algorithms and probabilistic techniques for autonomous robotics."],
    ["CSE 480", "Computer Ethics Seminar", "1-3, max. 5", "DIV", "", "", "Reading and discussion seminar on the ethical issues surrounding sociotechnical systems."],
    ["CSE 481", "Capstone Software Design", "5, max. 15", "", "CSE 312; CSE 332; CSE 351; and either CSE 331, CSE 333, or CSE 369.", "", "Student teams design and implement a software project involving multiple areas of the CSE curriculum."],
    ["CSE 482", "Capstone Software Design to Empower Underserved Populations", "5, max. 15", "DIV", "CSE 332; CSE 351; either CSE 331 or CSE 352.", "", "Team software project to empower marginalized or underserved populations (capstone)."],
    ["CSE 484", "Computer Security", "4", "", "CSE 332; CSE 351.", "", "Foundations of modern computer security."],
    ["CSE 486", "Introduction to Synthetic Biology", "3", "", "either MATH 136, MATH 207, MATH 307, AMATH 351, or CSE 311; and either MATH 208, MATH 308, or AMATH 352.", "", "Mathematical modeling and computer-aided design for synthetic biology."],
    ["CSE 487", "Advanced Systems and Synthetic Biology", "3", "", "E E 423/BIOEN 423/CHEM E 476/CSE 486.", "", "Advanced concepts in systems and synthetic biology."],
    ["CSE 488", "Laboratory Methods in Synthetic Biology", "4", "", "E E 423/BIOEN 423/CHEM E 476/CSE 486; and either CHEM 142, CHEM 143, or CHEM 145.", "", "Designs and builds transgenic bacteria."],
    ["CSE 490", "Special Topics in Computer Science and Engineering", "1-5, max. 15", "", "", "", "Topics of current interest not covered by other CSE undergraduate courses."],
    ["CSE 491", "Data Science and Society Seminar", "1", "", "", "", "Current topics related to the societal implications of data science."],
    ["CSE 492", "Undergraduate Seminar", "1-2, max. 5", "", "", "", "Seminars on current topics in computer science and engineering."],
    ["CSE 493", "Advanced Special Topics in Computer Science and Engineering", "1-5, max. 15", "", "", "", "Advanced topics in computer science and engineering."],
    ["CSE 494", "Guided Research in Computer Science and Engineering", "3/4, max. 8", "", "CSE 394. Credit/no-credit only.", "WSp", "Guided initial research experiences in computer science and engineering."],
    ["CSE 495", "Project Practicum", "1-5, max. 5", "", "", "", "A substantial computing project under instructor guidance."],
    ["CSE 496", "Honors Undergraduate Research", "1-9, max. 9", "", "", "", "Undergraduate honors research under a faculty sponsor."],
    ["CSE 498", "Undergraduate Research", "1-9, max. 9", "", "", "", "Undergraduate research under a faculty sponsor."],
    ["CSE 499", "Reading and Research", "1-24, max. 24", "", "", "", "Reading and research for advanced majors."],
    ["STAT 391", "Quantitative Introductory Statistics for Data Science", "4", "", "either CSE 312 or MATH 394/STAT 394.", "W", "Basic concepts of statistics, machine learning and data science, and their computational aspects."],
    ["BIOL 180", "Introductory Biology", "5", "NSc", "", "AWSpS", "Mendelian genetics, evolution, biodiversity of life forms, ecology, and conservation biology."],
]

# Allen School 2026-2027 teaching schedule (preliminary): quarters each course is planned for.
TEACHING_2026_27 = {
    "CSE 143": "A", "CSE 160": "AWSp", "CSE 163": "AWSp", "CSE 170": "W", "CSE 180": "AWSp", "CSE 190": "A",
    "CSE 197": "AWSp", "CSE 390": "AWSp", "CSE 311": "AWSp", "CSE 312": "AWSp", "CSE 331": "AWSp", "CSE 332": "AWSp",
    "CSE 333": "AWSp", "CSE 340": "ASp", "CSE 341": "AWSp", "CSE 344": "AWSp", "CSE 351": "AWSp", "CSE 369": "AW",
    "CSE 371": "AWSp", "CSE 391": "AWSp", "CSE 401": "WSp", "CSE 403": "AWSp", "CSE 421": "AWSp", "CSE 422": "A",
    "CSE 426": "W", "CSE 427": "W", "CSE 431": "W", "CSE 434": "WSp", "CSE 438": "Sp", "CSE 440": "AWSp",
    "CSE 442": "ASp", "CSE 443": "Sp", "CSE 444": "WSp", "CSE 446": "AWSp", "CSE 447": "AW", "CSE 451": "AWSp",
    "CSE 452": "AWSp", "CSE 453": "A", "CSE 455": "AW", "CSE 457": "AWSp", "CSE 458": "A", "CSE 461": "AWSp",
    "CSE 462": "Sp", "CSE 464": "Sp", "CSE 469": "AWSp", "CSE 470": "Sp", "CSE 473": "AWSp", "CSE 474": "AWSp",
    "CSE 478": "WSp", "CSE 484": "AWSp", "CSE 486": "A", "CSE 487": "Sp", "CSE 490": "AW", "CSE 493": "AWSp",
    "CSE 394": "A", "CSE 480": "AWSp", "CSE 492": "AWSp", "CSE 494": "WSp", "CSE 428": "Sp", "CSE 460": "W",
    "CSE 475": "AWSp", "CSE 481": "WSp", "CSE 482": "A", "CSE 373": "AWSp", "CSE 374": "Sp", "CSE 410": "Sp",
    "CSE 412": "W", "CSE 413": "Sp", "CSE 414": "AW", "CSE 415": "ASp", "CSE 416": "WSp", "CSE 417": "W",
}

CODE = r"(?:CSE|E E|MATH|STAT|AMATH|LING|CHEM E|CHEM|BIOEN|Q SCI|IND E|PHYS|BIOL)\s\d{3}"
PAGE = {"CSE": "cse", "STAT": "stat", "BIOL": "biol"}


def parse_prereq(text: str) -> tuple[list[dict], str | None]:
    """Catalog prerequisite sentence -> (groups, recommended). Every group must be met; one option per group."""
    text = text.replace("Credit/no-credit only.", "").strip()
    rec = None
    m = re.search(r";?\s*recommended:\s*(.*)$", text, re.I)
    if m:
        rec_codes = re.findall(CODE, m.group(1))
        rec = rec_codes[0] if rec_codes else None
        text = text[:m.start()]
    groups = []
    for seg in [s.strip(" .") for s in text.split(";") if s.strip(" .")]:
        seg = re.sub(r"^(and|either)\s+", "", seg.strip())
        grade = re.search(r"minimum grade of (\d\.\d)", seg)
        codes = re.findall(CODE, seg)
        if not codes:
            continue
        if " or " not in seg and "/" not in seg and len(codes) > 1:
            # "CSE 332 and CSE 351" / "CSE 458, CSE 459": each course is required
            for c in codes:
                groups.append({"any_of": [c], "concurrent_ok": False, "min_grade": None, "alt": None})
            continue
        if " or " in seg and " and " in seg and not seg.startswith("a minimum"):
            # "CSE 312 and CSE 332" style inside one segment is handled above; mixed cases split on ' and '
            parts = [p for p in re.split(r",?\s+and\s+", seg) if p]
            for p in parts:
                pc = re.findall(CODE, p)
                if pc:
                    groups.append({"any_of": pc, "concurrent_ok": False, "min_grade": None, "alt": None})
            continue
        groups.append({"any_of": codes, "concurrent_ok": False,
                       "min_grade": float(grade.group(1)) if grade else None, "alt": None})
    return groups, rec


def credits(raw: str) -> tuple[int, int]:
    nums = [int(x) for x in re.findall(r"\d+", raw.split("max")[0])]
    return (nums[0], max(nums)) if nums else (1, 1)


def build() -> dict:
    out = []
    for code, title, cr, areas, pre, offered, desc in ROWS:
        groups, rec = parse_prereq(pre)
        lo, hi = credits(cr)
        dept = code.rsplit(" ", 1)[0]
        quarters = offered or TEACHING_2026_27.get(code)
        source = "catalog" if offered else ("allen_2026_27" if code in TEACHING_2026_27 else None)
        out.append({
            "code": code, "title": title, "credits": lo, "credits_max": hi, "description": desc,
            "prereq_text": pre or "None listed.", "prereq": groups, "recommended": rec,
            "offered": quarters or None, "offered_source": source,
            "areas": [a.strip() for a in areas.split(",") if a.strip()],
            "url": f"https://www.washington.edu/students/crscat/{PAGE[dept]}.html#{dept.lower()}{code.split()[-1]}",
            "notes": None, "source_checked": CHECKED,
        })
    return {"source": "UW course catalog (CSE, STAT, BIOL) and Allen School 2026-27 teaching schedule, read 2026-12-24",
            "note": "Quarters marked allen_2026_27 are the Allen School's preliminary 2026-27 plan, not a promise.",
            "courses": out}


if __name__ == "__main__":
    data = build()
    OUT.write_text(json.dumps(data, indent=1) + "\n")
    print(f"wrote {len(data['courses'])} courses to {OUT}")
