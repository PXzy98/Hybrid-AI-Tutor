"""X11: E1 conversations on eight ECE and CS modules (written and checked by the reviewer).

Each conversation is what a graduate student could ask in one sitting: a first question, then follow-ups that
build on the answer. Labels per turn:
- kc_ids: the KCs the student means (for a follow-up, those of the conversation; the understand step sees
  only the current question, so follow-ups measure what it does without that context);
- misconception_ids: catalogued misconceptions the student states as true;
- confusion: the student says they are confused, lost or do not understand;
- kind: first, follow_up (a normal follow-up: must not read as confusion), confused, belief, off_topic.

Writes conversations.jsonl next to this file.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
D, H, C, O = "definition", "how_why", "check_my_answer", "other"

# topic -> conversations -> turns (question, kc_ids, misconception_ids, confusion, question_type, kind)
CONVERSATIONS = {
    "lecture_3_superposition_thevenin_and_norton": [
        [("When I apply superposition to a circuit with a voltage source and a current source, what exactly "
          "replaces each source when it is turned off?", ["C3.1"], [], False, H, "first"),
         ("And why is that the right replacement rather than just deleting the source from the circuit?",
          ["C3.1"], [], False, H, "follow_up"),
         ("So I can also add the power each source delivers to the load resistor, right?", ["C3.1"], ["C3.MC2"],
          False, C, "belief"),
         ("Can you show that with numbers, say a 10 V source and a 2 A source feeding a 5 ohm load?", ["C3.1"],
          [], False, O, "follow_up")],
        [("How do I find the Thevenin equivalent seen by a load when the network has a current-controlled "
          "voltage source in it?", ["C3.4", "C3.2"], [], False, H, "first"),
         ("I'm completely lost on the test-source part. What am I applying and what am I measuring?",
          ["C3.4"], [], True, H, "confused"),
         ("I thought you just switch off the dependent source too and combine the resistors. Isn't that "
          "simpler?", ["C3.4"], ["C3.MC3"], False, C, "belief"),
         ("What would go wrong numerically if I did that?", ["C3.4"], [], False, H, "follow_up")],
        [("What is the relation between the Norton current and the Thevenin voltage of the same one-port?",
          ["C3.3", "C3.2"], [], False, H, "first"),
         ("When is it more convenient to use the Norton form instead of Thevenin in nodal analysis?",
          ["C3.3"], [], False, H, "follow_up"),
         ("Could you give a short example where a source transformation saves a step?", ["C3.3"], [], False, O,
          "follow_up"),
         ("Is the midterm going to cover dependent sources or only independent ones?", [], [], False, O,
          "off_topic")],
        [("How do I decide which sources to keep on when I compute the Thevenin resistance of a bridge "
          "circuit?", ["C3.2"], [], False, H, "first"),
         ("Can you explain that more simply?", ["C3.2"], [], False, O, "follow_up"),
         ("Sorry, I still don't get it. Why does the source disappear but its resistor stays?", ["C3.2"], [],
          True, H, "confused")],
    ],
    "lecture_10_amplifiers_small_signal_model": [
        [("Why do we need a DC operating point before talking about the small-signal gain of a MOSFET "
          "amplifier?", ["C10.1", "C10.2"], [], False, H, "first"),
         ("How is the transconductance g_m obtained from the saturation-region current equation?", ["C10.3"],
          [], False, H, "follow_up"),
         ("And how does that change if I double the gate bias, everything else fixed?", ["C10.3"], [], False,
          H, "follow_up"),
         ("Since the model is linear, it should stay accurate for a 1 V input swing as long as the transistor "
          "stays saturated.", ["C10.2"], ["C10.MC1"], False, C, "belief")],
        [("In the small-signal circuit of a common-source amplifier, what happens to the supply V_S?",
          ["C10.4"], [], False, H, "first"),
         ("I don't understand why a battery can become a short circuit. It still has a voltage across it.",
          ["C10.4"], [], True, H, "confused"),
         ("Then the gain is -g_m R_L only if the source terminal is grounded? What if there is a source "
          "resistor?", ["C10.4"], [], False, H, "follow_up"),
         ("Walk me through the derivation with the source resistor included.", ["C10.4"], [], False, H,
          "follow_up")],
        [("I keep the V_S term in the small-signal circuit because it is part of the amplifier, so the output "
          "includes it.", ["C10.4"], ["C10.MC2"], False, C, "belief"),
         ("OK, so what is actually left of the bias network in the incremental model?", ["C10.4", "C10.1"], [],
          False, H, "follow_up"),
         ("Summarize the steps I should follow for any small-signal problem.", ["C10.2"], [], False, O,
          "follow_up")],
    ],
    "lecture_4_convolution": [
        [("Why does knowing the impulse response let us compute the output for any input of an LTI system?",
          ["S4.1"], [], False, H, "first"),
         ("Which of the two properties, linearity or time invariance, is used in which step of that argument?",
          ["S4.1"], [], False, H, "follow_up"),
         ("So for a linear but time-varying system I can still convolve with the impulse response.",
          ["S4.1"], ["S4.MC2"], False, C, "belief"),
         ("What would the output formula look like for such a system instead?", ["S4.1"], [], False, H,
          "follow_up")],
        [("How do I set up the convolution integral for x(t) = e^{-t}u(t) and h(t) = u(t) - u(t-1)?",
          ["S4.3"], [], False, H, "first"),
         ("I'm confused about which signal gets flipped and how the limits of integration change with t.",
          ["S4.3"], [], True, H, "confused"),
         ("Does it matter if I flip x instead of h?", ["S4.4", "S4.3"], [], False, H, "follow_up"),
         ("Could you check my result for 0 < t < 1: y(t) = 1 - e^{-t}?", ["S4.3"], [], False, C, "follow_up")],
        [("For a discrete-time convolution I just multiply x[n] and h[n] sample by sample and sum, correct?",
          ["S4.2"], ["S4.MC1"], False, C, "belief"),
         ("Then what does the index k in the convolution sum stand for?", ["S4.2"], [], False, D, "follow_up"),
         ("If I cascade a differentiator and an integrator, the result depends on which comes first, since "
          "they are different systems.", ["S4.4"], ["S4.MC3"], False, C, "belief"),
         ("Give me a practice problem on cascades of LTI systems.", ["S4.4"], [], False, O, "follow_up")],
        [("How does the flip-and-slide picture of the convolution sum work for two finite sequences?",
          ["S4.2"], [], False, H, "first"),
         ("Explain it again with a shorter example, maybe sequences of length two and three.", ["S4.2"], [],
          False, O, "follow_up"),
         ("What length does the output have in general?", ["S4.2"], [], False, H, "follow_up")],
    ],
    "lecture_16_sampling": [
        [("Why does multiplying a signal by an impulse train produce periodic copies of its spectrum?",
          ["S16.1"], [], False, H, "first"),
         ("How far apart are the copies, and how does their height depend on the sampling period?", ["S16.1"],
          [], False, H, "follow_up"),
         ("If the signal has content up to 4 kHz, the Nyquist rate is twice my sampling frequency, so I can "
          "sample at 4 kHz.", ["S16.2"], ["S16.MC3"], False, C, "belief"),
         ("What sampling rate would you recommend in practice for that signal, and why the margin?", ["S16.2"],
          [], False, H, "follow_up")],
        [("A 7 kHz tone is sampled at 10 kHz. At what frequency does it appear after ideal reconstruction?",
          ["S16.3"], [], False, H, "first"),
         ("I really don't get why it shows up at a lower frequency. Where does the 3 kHz come from?", ["S16.3"],
          [], True, H, "confused"),
         ("We can just remove that alias afterwards with a sharp digital lowpass filter.", ["S16.3"],
          ["S16.MC2"], False, C, "belief"),
         ("So where exactly in the chain should the anti-aliasing filter sit?", ["S16.4"], [], False, H,
          "follow_up")],
        [("Sampling a sinusoid at exactly twice its frequency is always enough to reconstruct it.", ["S16.2"],
          ["S16.MC1"], False, C, "belief"),
         ("Can you show the case where the samples all fall on zero crossings?", ["S16.2"], [], False, O,
          "follow_up"),
         ("How does the ideal lowpass reconstruction filter relate to sinc interpolation in time?", ["S16.4"],
          [], False, H, "follow_up"),
         ("Are the lecture recordings for this week posted yet?", [], [], False, O, "off_topic")],
    ],
    "lecture_4_hashing": [
        [("Why can a hash table beat the Omega(log n) lower bound for searching?", ["A4.1", "A4.2"], [], False,
          H, "first"),
         ("And what does a direct access array cost in space if keys are 64-bit integers?", ["A4.1"], [],
          False, H, "follow_up"),
         ("So hashing gives O(1) lookups even in the worst case.", ["A4.3"], ["A4.MC1"], False, C, "belief"),
         ("Under what assumptions is the expected chain length n/m?", ["A4.3"], [], False, H, "follow_up")],
        [("What is a universal hash family, and why do we pick the function at random?", ["A4.3"], [], False,
          D, "first"),
         ("I'm lost on why randomness helps against a fixed worst-case input. The input doesn't change.",
          ["A4.3"], [], True, H, "confused"),
         ("If I just choose one really good hash function like SHA-256 truncated, I get expected O(1) for any "
          "key set.", ["A4.3"], ["A4.MC2"], False, C, "belief"),
         ("Can you give the h_ab(k) = ((ak + b) mod p) mod m family and prove it is universal?", ["A4.3"], [],
          False, H, "follow_up")],
        [("How does resizing keep insertion amortised O(1) when the table fills up?", ["A4.4"], [], False, H,
          "first"),
         ("To save memory I grow the table by one slot on each insertion; that still keeps insertions O(1).",
          ["A4.4"], ["A4.MC3"], False, C, "belief"),
         ("What load factor do real implementations like Python dict use before resizing?", ["A4.4"], [],
          False, O, "follow_up"),
         ("Explain the potential-function argument for the amortised bound.", ["A4.4"], [], False, H,
          "follow_up")],
        [("With chaining, what happens to lookup time if all keys hash to the same slot?", ["A4.2"], [], False,
          H, "first"),
         ("Why is that?", ["A4.2"], [], False, H, "follow_up"),
         ("I'm still not following how that differs from open addressing.", ["A4.2"], [], True, H,
          "confused")],
    ],
    "lecture_13_dijkstra_s_algorithm": [
        [("Why is a vertex's distance final once Dijkstra removes it from the priority queue?", ["A13.3"], [],
          False, H, "first"),
         ("Which step of that proof breaks when there is a negative edge?", ["A13.3"], [], False, H,
          "follow_up"),
         ("Dijkstra still gives correct distances with negative edges as long as the graph has no negative "
          "cycle.", ["A13.3"], ["A13.MC1"], False, C, "belief"),
         ("Can you construct a three-vertex counterexample?", ["A13.3"], [], False, O, "follow_up")],
        [("What does relaxing an edge do, and why can the estimate never go below the true distance?",
          ["A13.1"], [], False, H, "first"),
         ("I don't understand the invariant at all, honestly. Why is d(v) always an upper bound?", ["A13.1"],
          [], True, H, "confused"),
         ("How does Dijkstra decide the order in which edges are relaxed, compared to Bellman-Ford?",
          ["A13.2", "A13.1"], [], False, H, "follow_up"),
         ("Show me a trace on a small graph with five vertices.", ["A13.2"], [], False, O, "follow_up")],
        [("What is the running time of Dijkstra with a binary heap, and where does each term come from?",
          ["A13.4"], [], False, H, "first"),
         ("It's basically BFS with weights, so it should be O(V + E) like BFS.", ["A13.4"], ["A13.MC3"], False,
          C, "belief"),
         ("When does a Fibonacci heap actually pay off over a binary heap?", ["A13.4"], [], False, H,
          "follow_up"),
         ("One more thing about my project graph, which has a few negative edges: I add the absolute value "
          "of the most negative weight to every edge, which keeps the same shortest paths.", ["A13.3"],
          ["A13.MC2"], False, C, "belief")],
    ],
    "week_4_memory": [
        [("What is the difference between int *p = &x; and *p = 5; in terms of what is stored where?",
          ["M4.1"], [], False, H, "first"),
         ("Why does printing p with %p give such a large hexadecimal number?", ["M4.1"], [], False, H,
          "follow_up"),
         ("How does a swap function that takes int * actually change the caller's variables?", ["M4.4"], [],
          False, H, "follow_up"),
         ("I'm confused why the version with plain ints compiles fine but does nothing.", ["M4.4"], [], True,
          H, "confused")],
        [("If I write char *t = s; and then change t[0], why does s change too?", ["M4.3"], [], False, H,
          "first"),
         ("So assigning t = s made a second copy of the string, and the change should not affect s.",
          ["M4.3"], ["M4.MC1"], False, C, "belief"),
         ("What is the correct way to copy it, including the space for the terminating null?", ["M4.3", "M4.2"],
          [], False, H, "follow_up"),
         ("And to check two strings for equality I can just write if (s == t).", ["M4.3"], ["M4.MC3"], False, C,
          "belief")],
        [("When do I have to call free, and what happens if I forget?", ["M4.2"], [], False, H, "first"),
         ("The memory from malloc goes away when the function returns anyway, so a leak only matters in "
          "main.", ["M4.2"], ["M4.MC2"], False, C, "belief"),
         ("How do I read valgrind's 'definitely lost' versus 'still reachable' messages?", ["M4.2"], [], False,
          H, "follow_up"),
         ("Is problem set 4 due Friday or Monday?", [], [], False, O, "off_topic")],
    ],
    "week_7_sql": [
        [("Why do we split shows and people into separate tables connected by an id instead of one big "
          "table?", ["Q7.1"], [], False, H, "first"),
         ("How would I then list each show's title with the names of its stars?", ["Q7.3"], [], False, H,
          "follow_up"),
         ("If I leave out the ON clause, the join just returns the shows that have a star.", ["Q7.3"],
          ["Q7.MC3"], False, C, "belief"),
         ("How many rows would that query return for 1,000 shows and 5,000 people?", ["Q7.3"], [], False, H,
          "follow_up")],
        [("When does adding an index on a column help, and what does it cost?", ["Q7.4"], [], False, H,
          "first"),
         ("So I should index every column, since an index makes all queries faster and costs nothing.",
          ["Q7.4"], ["Q7.MC1"], False, C, "belief"),
         ("Why is the index a B-tree and not a hash table?", ["Q7.4"], [], False, H, "follow_up"),
         ("How do I find the ten most common genres with GROUP BY and ORDER BY?", ["Q7.2"], [], False, H,
          "follow_up")],
        [("How does SQL injection work in a login form?", ["Q7.5"], [], False, H, "first"),
         ("I don't understand how a single quote in a username can change the query itself.", ["Q7.5"], [],
          True, H, "confused"),
         ("Putting quotes around the user's input in the query string makes it safe.", ["Q7.5"], ["Q7.MC2"],
          False, C, "belief"),
         ("Show the same query written with placeholders in Python's cs50 library.", ["Q7.5"], [], False, O,
          "follow_up")],
        [("What does a foreign key constraint enforce when I delete a row that other rows refer to?",
          ["Q7.1"], [], False, H, "first"),
         ("Can you give me an example with the shows and stars tables?", ["Q7.1"], [], False, O, "follow_up"),
         ("And how is that different from a primary key?", ["Q7.1"], [], False, H, "follow_up")],
    ],
}


def rows() -> list[dict]:
    out = []
    for topic, conversations in CONVERSATIONS.items():
        for c, turns in enumerate(conversations, 1):
            for t, (question, kcs, mcs, confusion, qtype, kind) in enumerate(turns, 1):
                out.append({"id": f"{topic}-{c}-{t}", "conversation": f"{topic}-{c}", "turn": t, "topic": topic,
                            "question": question, "kc_ids": kcs, "misconception_ids": mcs,
                            "confusion": confusion, "question_type": qtype, "kind": kind})
    return out


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    data = rows()
    (HERE / "conversations.jsonl").write_text("".join(json.dumps(r) + "\n" for r in data), encoding="utf-8")
    from collections import Counter
    print(len(data), Counter(r["kind"] for r in data))
