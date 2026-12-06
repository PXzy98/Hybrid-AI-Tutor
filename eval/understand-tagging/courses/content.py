"""X11: knowledge components and misconceptions of eight ECE and CS modules of the open packs, for E1.

Written by the reviewer from the lecture topics (the product drafts them with the local model, task S15, and
an instructor reviews them). Topic IDs are module codes as `scripts/build_demo.py` forms them.
"""
from app.learner.content import KC, ContentStore, Misconception, TopicContent


def kc(kc_id, name, definition, difficulty="intermediate", prerequisites=()):
    return KC(id=kc_id, name=name, definition=definition, difficulty=difficulty,
              prerequisites=list(prerequisites))


def mc(mc_id, kc_id, statement, correction):
    return Misconception(id=mc_id, kc=kc_id, statement=statement, correction=correction, status="active")


TOPICS = [
    TopicContent(topic="lecture_3_superposition_thevenin_and_norton", name="Superposition, Thevenin and Norton", kcs=[
        kc("C3.1", "Superposition", "In a linear circuit the response to several independent sources is the sum "
           "of the responses to each source alone, the others turned off.", "basic"),
        kc("C3.2", "Thevenin equivalent", "A linear one-port behaves as a voltage source (open-circuit voltage) "
           "in series with a resistance (seen with independent sources off).", prerequisites=["C3.1"]),
        kc("C3.3", "Norton equivalent and source transformation", "The same one-port as a current source "
           "(short-circuit current) in parallel with the Thevenin resistance.", prerequisites=["C3.2"]),
        kc("C3.4", "Equivalents with dependent sources", "Dependent sources stay on; the resistance is found by "
           "applying a test source and measuring the ratio.", "advanced", ["C3.2"]),
    ], misconceptions=[
        mc("C3.MC1", "C3.1", "To turn off a voltage source you replace it with an open circuit.",
           "A turned-off voltage source is a short circuit; a turned-off current source is an open circuit."),
        mc("C3.MC2", "C3.1", "Powers from each source can be added by superposition.",
           "Power is quadratic in voltage or current; superposition applies to voltages and currents only."),
        mc("C3.MC3", "C3.4", "Dependent sources are turned off like independent ones when finding R_th.",
           "Dependent sources are kept; use a test source."),
    ]),
    TopicContent(topic="lecture_10_amplifiers_small_signal_model", name="Amplifiers: small-signal model", kcs=[
        kc("C10.1", "Operating point (bias)", "The DC voltages and currents around which the circuit is "
           "linearised; chosen to keep the MOSFET in saturation.", "basic"),
        kc("C10.2", "Small-signal linearisation", "Around the operating point a nonlinear device is replaced by "
           "the tangent of its characteristic; valid only for small deviations.", prerequisites=["C10.1"]),
        kc("C10.3", "MOSFET small-signal model", "A voltage-controlled current source g_m v_gs with "
           "g_m = K (V_GS - V_T) in the SCS model.", prerequisites=["C10.2"]),
        kc("C10.4", "Small-signal gain of a common-source amplifier", "DC sources become shorts (voltage) or "
           "opens (current); the gain is -g_m R_L.", "advanced", ["C10.3"]),
    ], misconceptions=[
        mc("C10.MC1", "C10.2", "The small-signal model holds for any input amplitude as long as the MOSFET "
           "stays in saturation.", "It is a first-order approximation; large swings add distortion."),
        mc("C10.MC2", "C10.4", "DC supply voltages stay in the small-signal circuit unchanged.",
           "A DC voltage source has no small-signal variation: it becomes a short."),
    ]),
    TopicContent(topic="lecture_4_convolution", name="Convolution", kcs=[
        kc("S4.1", "Impulse response of an LTI system", "Linearity and time invariance make the response to "
           "a unit impulse characterise the system completely.", "basic"),
        kc("S4.2", "Convolution sum", "y[n] = sum over k of x[k] h[n-k] for discrete-time LTI systems.",
           prerequisites=["S4.1"]),
        kc("S4.3", "Convolution integral", "y(t) = integral of x(tau) h(t - tau) dtau; flip, shift, multiply, "
           "integrate.", prerequisites=["S4.1"]),
        kc("S4.4", "Properties of convolution", "Commutative, associative (cascades) and distributive "
           "(parallel connections).", "advanced", ["S4.2", "S4.3"]),
    ], misconceptions=[
        mc("S4.MC1", "S4.2", "Convolution multiplies the input and the impulse response point by point.",
           "Each output sample is a weighted sum over all shifts; pointwise products appear only after a "
           "Fourier transform."),
        mc("S4.MC2", "S4.1", "Any linear system's output is the input convolved with its impulse response.",
           "Time invariance is needed too; a time-varying system has a different response for each shift."),
        mc("S4.MC3", "S4.4", "Swapping two LTI systems in a cascade changes the overall output.",
           "Convolution is commutative and associative, so the order does not matter."),
    ]),
    TopicContent(topic="lecture_16_sampling", name="Sampling", kcs=[
        kc("S16.1", "Sampling as impulse-train modulation", "Multiplying by a periodic impulse train makes "
           "the spectrum periodic: copies at multiples of the sampling frequency.", "basic"),
        kc("S16.2", "Sampling theorem and Nyquist rate", "A band-limited signal is determined by its samples "
           "if the sampling frequency exceeds twice its highest frequency.", prerequisites=["S16.1"]),
        kc("S16.3", "Aliasing", "Below the Nyquist rate the spectral copies overlap and high frequencies "
           "appear as low ones.", prerequisites=["S16.2"]),
        kc("S16.4", "Reconstruction and anti-aliasing filters", "An ideal lowpass filter interpolates the "
           "samples; a lowpass filter before sampling limits the bandwidth.", "advanced", ["S16.2"]),
    ], misconceptions=[
        mc("S16.MC1", "S16.2", "Sampling at exactly twice the highest frequency is always enough.",
           "The theorem needs strictly more than twice; at exactly twice a sinusoid can be sampled at its zeros."),
        mc("S16.MC2", "S16.3", "Aliasing can be removed by filtering after sampling.",
           "Once copies overlap the information is lost; filter before sampling."),
        mc("S16.MC3", "S16.2", "The Nyquist rate is twice the sampling frequency.",
           "The Nyquist rate is twice the signal's highest frequency."),
    ]),
    TopicContent(topic="lecture_4_hashing", name="Hashing", kcs=[
        kc("A4.1", "Direct access arrays and the comparison lower bound", "Searching by comparisons needs "
           "Omega(log n); a direct access array indexes by the key itself.", "basic"),
        kc("A4.2", "Hash functions and chaining", "A hash function maps a large key space to m slots; "
           "colliding keys are kept in a chain.", prerequisites=["A4.1"]),
        kc("A4.3", "Universal hashing", "Choosing the hash function at random from a universal family gives "
           "expected O(1 + n/m) per operation for any input.", "advanced", ["A4.2"]),
        kc("A4.4", "Load factor and resizing", "Growing the table by a constant factor when it fills keeps "
           "insertion amortised O(1).", prerequisites=["A4.2"]),
    ], misconceptions=[
        mc("A4.MC1", "A4.3", "A hash table guarantees O(1) lookup in the worst case.",
           "The bound is expected (or amortised); an unlucky or adversarial input can make a chain long."),
        mc("A4.MC2", "A4.3", "A good fixed hash function gives expected O(1) for every set of keys.",
           "For any fixed function an adversary can choose colliding keys; randomness over the family is needed."),
        mc("A4.MC3", "A4.4", "Growing the table by one slot on each insert keeps insertion O(1).",
           "Growing by a constant amount gives quadratic total cost; grow by a constant factor."),
    ]),
    TopicContent(topic="lecture_13_dijkstra_s_algorithm", name="Dijkstra's algorithm", kcs=[
        kc("A13.1", "Relaxation and shortest-path estimates", "Relaxing an edge lowers d(v) to d(u) + w(u, v) "
           "when that is smaller; estimates never go below the true distance.", "basic"),
        kc("A13.2", "Dijkstra's algorithm", "Repeatedly take the vertex with the smallest estimate from a "
           "priority queue and relax its outgoing edges.", prerequisites=["A13.1"]),
        kc("A13.3", "Non-negative weights and correctness", "With non-negative weights a vertex's estimate is "
           "final when it is removed from the queue.", "advanced", ["A13.2"]),
        kc("A13.4", "Running time and priority queues", "O((V + E) log V) with a binary heap, O(V log V + E) "
           "with a Fibonacci heap.", prerequisites=["A13.2"]),
    ], misconceptions=[
        mc("A13.MC1", "A13.3", "Dijkstra works with negative edge weights as long as there is no negative cycle.",
           "A negative edge can lower a vertex's distance after it was finalised; use Bellman-Ford."),
        mc("A13.MC2", "A13.3", "Adding the same constant to every edge weight removes negative weights without "
           "changing the shortest paths.", "It penalises paths with more edges; Johnson's reweighting uses "
           "potentials instead."),
        mc("A13.MC3", "A13.4", "Dijkstra is BFS with weights, so it runs in O(V + E).",
           "The priority queue adds a logarithmic factor (or a Fibonacci heap's amortised costs)."),
    ]),
    TopicContent(topic="week_4_memory", name="Memory", kcs=[
        kc("M4.1", "Pointers and addresses", "A pointer holds an address; & takes an address and * follows it.",
           "basic"),
        kc("M4.2", "Dynamic allocation", "malloc returns heap memory that stays until free; forgetting free "
           "leaks it (valgrind finds leaks and invalid accesses).", prerequisites=["M4.1"]),
        kc("M4.3", "Strings as char pointers", "A string is the address of its first char; copying needs new "
           "memory and strcpy, comparing needs strcmp.", prerequisites=["M4.1"]),
        kc("M4.4", "Stack, heap and passing by reference", "Locals live on the stack and vanish on return; a "
           "function changes the caller's variables only through their addresses.", "advanced", ["M4.1"]),
    ], misconceptions=[
        mc("M4.MC1", "M4.3", "Assigning one string variable to another copies the string.",
           "It copies the address; both names point to the same characters."),
        mc("M4.MC2", "M4.2", "Memory from malloc is freed automatically when the function returns.",
           "Heap memory stays until free is called; only stack memory is released on return."),
        mc("M4.MC3", "M4.3", "Comparing two strings with == compares their characters.",
           "== compares the addresses; use strcmp."),
    ]),
    TopicContent(topic="week_7_sql", name="SQL", kcs=[
        kc("Q7.1", "Tables and keys", "Rows and columns; a primary key identifies a row, a foreign key refers "
           "to a row of another table.", "basic"),
        kc("Q7.2", "Queries with SELECT", "SELECT with WHERE, GROUP BY, ORDER BY and aggregate functions.",
           "basic", ["Q7.1"]),
        kc("Q7.3", "Joins", "Combining tables on a matching key with JOIN ... ON.", prerequisites=["Q7.1", "Q7.2"]),
        kc("Q7.4", "Indexes", "A B-tree index speeds up searches on a column at the cost of space and slower "
           "writes.", "advanced", ["Q7.2"]),
        kc("Q7.5", "SQL injection and placeholders", "User input pasted into a query can change it; "
           "parameterised queries keep data and code apart.", "advanced", ["Q7.2"]),
    ], misconceptions=[
        mc("Q7.MC1", "Q7.4", "An index makes every query faster at no cost.",
           "It costs space and slows inserts and updates; it helps only queries that use the column."),
        mc("Q7.MC2", "Q7.5", "Pasting user input into a query is safe if you put quotes around it.",
           "The input can contain a quote itself; use placeholders."),
        mc("Q7.MC3", "Q7.3", "A join without an ON condition returns only the matching rows.",
           "Without a condition every row is paired with every row (a Cartesian product)."),
    ]),
]


def content() -> ContentStore:
    return ContentStore(TOPICS, source="eval/understand-tagging/courses")
