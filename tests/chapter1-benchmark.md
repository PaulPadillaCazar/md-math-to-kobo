# Chapter 1: Biomolecular Systems as Constrained Stochastic Plants

If you spent your engineering training designing controllers for quadrotors, chemical reactors, or inverted pendulums, you carry a handful of deep, unspoken assumptions about what a "plant" is. You assume your state vector lives happily in $\mathbb{R}^n$, so if an error signal flips sign, your actuator can push backward just as easily as it pushes forward. You assume that when you wire Block A's output into Block B's input, Block B does not secretly drain Block A's battery or shift Block A's poles. You assume noise is a polite, zero-mean Gaussian hiss sitting on top of a clean deterministic trajectory—something an optimal Kalman filter can scrub away.

Now throw almost all of that out the window, because we are stepping inside a living cell.

A living cell is not a silicon microchip with a dedicated power rail; it is a crowded, microscopic bag of reacting molecules where the state variables are nonnegative integer molecule counts, the "wires" are diffusing proteins bumping into DNA at random, and the "controller" must be built out of the exact same noisy, resource-hungry chemistry as the plant it is trying to regulate. Transitioning from engineered electromechanical plants to living cells triggers four fundamental mathematical and physical breakdowns: **positive-orthant constraints** (you cannot synthesize −5 molecules), **intrinsic molecular noise** at low copy numbers (random jumps alter even the *average* behavior of nonlinear plants), **metabolic burden and shared resource coupling** (every gene pulls from the same finite pool of cellular machinery), and the **physical subtraction problem** (nature has no differential op-amp, so subtracting two signals requires destroying molecules in pairs).

> **Figure 1.1 — Why Textbook Control Assumptions Break Down Inside a Living Cell**
>
> Transitioning from engineered silicon plants to living cells breaks four foundational control assumptions:
> 1. **State Space:** Continuous bidirectional states in R^n become discrete nonnegative molecule counts in Z_>=0^n.
> 2. **Noise Structure:** Polite additive Gaussian sensor/process noise becomes multiplicative, state-dependent Poisson jump noise.
> 3. **Signal Subtraction:** Clean differential summing junctions (e = r - y) require pairwise molecular sequestration/annihilation.
> 4. **Modularity & Power:** Isolated power rails and buffered blocks become a single shared pool of cellular machinery (RNAP, ribosomes, proteases).

This self-contained study guide unpacks Chapter 1 of *Feedback Control of Living Systems*—grounded in the cybergenetic and biomolecular control frameworks developed by Mustafa Khammash, Maurice Filo, and collaborators—translating every biological mechanism into the state-space, Markovian, and convex-optimization language you already know. By the end, you will understand how to formulate a living cell as a constrained stochastic plant, see quantitatively where deterministic ODEs and moment closures fail, appreciate the information-theoretic floor on noise suppression, and have working derivations and Python scripts (Gillespie SSA, semidefinite programming, and Finite State Projection) to test these ideas yourself.

---

## 1.1 Mathematical Problem Formulation: From Counting Molecules to Differential Equations

Let us start by asking a deceptively simple question: *What is the state of a living cell?*

Inside a tiny bacterium, a key regulatory protein or messenger RNA (mRNA) molecule might exist in only 5, 10, or 50 copies. At those numbers, talking about a smooth "concentration" is a bit like describing the number of people in a small elevator as a continuous fluid density. When one person walks out, the density does not drift smoothly downward; the headcount jumps instantaneously by −1. So if we want to be honest to the physics, we must begin with discrete integer counts and random jump times, and only *later* ask when we are allowed to blur our eyes and write down ordinary differential equations (ODEs).

### Chemical Reaction Networks (CRNs) as Input-Output Systems

In control theory, we love canonical representations like $\dot{x} = Ax + Bu$. In biomolecular control, our universal modeling language is the **Input-Output Chemical Reaction Network (I/O CRN)**. Imagine a well-stirred microscopic vessel containing $n$ distinct chemical species—call them $X_1, X_2, \dots, X_n$—participating in $m$ elementary reaction channels $\mathcal{R}_1, \dots, \mathcal{R}_m$. Each reaction channel $\mathcal{R}_j$ is written like a recipe that consumes some molecules and produces others:

$$\mathcal{R}_j : \nu_{1j} X_1 + \dots + \nu_{nj} X_n \xrightarrow{\lambda_j(x, u, \theta)} \nu'_{1j} X_1 + \dots + \nu'_{nj} X_n$$

Here $\nu_{ij} \in \mathbb{Z}_{\ge 0}$ is the number of molecules of species $X_i$ consumed (the *reactant stoichiometry*), and $\nu'_{ij} \in \mathbb{Z}_{\ge 0}$ is the number produced (the *product stoichiometry*). Whenever reaction $\mathcal{R}_j$ fires once, the discrete state vector $X(t) = (X_1(t), \dots, X_n(t))^\top \in \mathbb{Z}_{\ge 0}^n$ jumps instantaneously by the **net stoichiometric update vector** $\Delta_j = \nu'_j - \nu_j \in \mathbb{Z}^n$.

Stack all $m$ update vectors side by side as columns, and you get the **stoichiometric matrix** $S \in \mathbb{Z}^{n \times m}$:

$$S = \begin{bmatrix} \Delta_1 & \Delta_2 & \cdots & \Delta_m \end{bmatrix}$$

Think of $S$ as your system's "input-to-state wiring matrix"—except instead of continuous actuator channels, its columns tell you the exact discrete integer jump caused by each chemical reaction.

Now, how often does reaction $\mathcal{R}_j$ fire? That is governed by its **propensity function** $\lambda_j(x, u, \theta) \in \mathbb{R}_{\ge 0}$, which depends on the current state $x$, external or control inputs $u$, and kinetic parameters $\theta$. Intuitively, $\lambda_j(x)\,dt$ is the probability that reaction $\mathcal{R}_j$ fires once during the next infinitesimal slice of time $[t, t + dt)$. To keep the physics sane, $\lambda_j(x)$ must vanish whenever there are not enough reactant molecules available to fire the reaction (if $x + \Delta_j \notin \mathbb{Z}_{\ge 0}^n$, then $\lambda_j(x) = 0$).

Under standard **mass-action kinetics**—which simply counts how many distinct combinations of reactant molecules can collide in a well-mixed soup—the propensity takes a combinatorially exact falling-factorial form:

$$\lambda_j(x) = \kappa_j \prod_{i=1}^{n} \frac{x_i!}{(x_i - \nu_{ij})!\,\nu_{ij}!} \quad \text{or equivalently} \quad \tilde{\kappa}_j \prod_{i=1}^{n} (x_i)_{\nu_{ij}}$$

where $(x_i)_l \triangleq x_i(x_i - 1)\cdots(x_i - l + 1)$ is the falling factorial and $\kappa_j > 0$ is a rate constant. Pause and notice why that falling factorial matters. If a reaction requires *two* molecules of species $X$ to collide ($2X \to \emptyset$), the number of distinct pairs you can form from $x$ molecules is $\binom{x}{2} = \frac{1}{2}x(x-1)$, *not* $\frac{1}{2}x^2$. If $x = 1$, a lone molecule cannot collide with itself, so $\frac{1}{2}x(x-1) = 0$. That tiny "−1" looks harmless when $x = 10{,}000$, yet when $x = 2$, it cuts the reaction rate in half and creates genuine surprises we will uncover in Section 1.2.

### Continuous-Time Markov Chains and Kurtz's Random Time-Change

Because each reaction fires memorylessly with instantaneous hazard rate $\lambda_j(X(t))$, the trajectory $X(t) \in \mathbb{Z}_{\ge 0}^n$ is a **Continuous-Time Markov Chain (CTMC)**.

There is a gorgeous way to write the exact sample-path dynamics of this CTMC, introduced by Thomas Kurtz, that makes stochastic CRNs look startlingly like stochastic differential equations. Suppose we hand each reaction channel $\mathcal{R}_j$ its own independent, standard **unit-rate Poisson process** $Y_j(\cdot)$ (an alarm clock that rings at random exponential intervals averaging 1 unit of internal time). Instead of letting clock $j$ tick in ordinary wall-clock time $t$, we run it on an internal "integrated propensity clock" $\tau_j(t) = \int_0^t \lambda_j(X(s))\,ds$: when propensities are large, the clock races ahead and fires rapidly; when propensities drop to zero, the clock freezes. The exact state of the cell at time $t$ is then **Kurtz's random time-change representation**:

$$X(t) = X(0) + \sum_{j=1}^{m} \Delta_j\, Y_j\!\left(\int_0^t \lambda_j(X(s), u(s), \theta)\,ds\right)$$

Take a moment to appreciate how clean this equation is. Every single stochastic trajectory of a living cell—from gene switching to molecular oscillations—is literally just a weighted sum of time-warped Poisson counters. Moreover, by subtracting the mean rate $\int_0^t \lambda_j\,ds$ from each Poisson process, we define the centered martingales $\tilde{Y}_j(\tau) \triangleq Y_j(\tau) - \tau$, splitting the dynamics into a familiar "drift plus zero-mean noise" decomposition:

$$X(t) = X(0) + \underbrace{\int_0^t S\,\lambda(X(s))\,ds}_{\text{mean drift}} + \underbrace{\sum_{j=1}^{m} \Delta_j\,\tilde{Y}_j\!\left(\int_0^t \lambda_j(X(s))\,ds\right)}_{\text{zero-mean jump martingale}}$$

In control terms, the stochasticity is not an external disturbance tacked onto the output of the plant; it is **multiplicative, state-dependent jump noise** whose variance scales directly with the reaction rates themselves.

### The Chemical Master Equation (CME): An Infinite-Dimensional Linear ODE

Sample paths are noisy, so what if we step back and ask how the *probability distribution* $P(x, t) \triangleq \mathbb{P}(X(t) = x)$ evolves over time? Because $X(t)$ is a CTMC, probability flows between integer lattice states just like water flowing between tanks—except there may be infinitely many tanks. Balancing the probability flowing *into* state $x$ (from neighboring states $x - \Delta_j$) against the probability flowing *out* of state $x$ yields the **Chemical Master Equation (CME)**:

$$\frac{\partial P(x, t)}{\partial t} = \sum_{j=1}^{m} \Big[\lambda_j(x - \Delta_j)\,P(x - \Delta_j, t) - \lambda_j(x)\,P(x, t)\Big]$$

Here is the great irony of the CME: even if the underlying biochemical network is wildly nonlinear (full of dimerizations, cooperative binding, and feedback switches), the CME itself is a **strictly linear ODE** in the probability vector $p(t)$:

$$\dot{p}(t) = A\,p(t)$$

where the transition-rate matrix $A$ is independent of time (for autonomous systems), has nonpositive diagonal entries, nonnegative off-diagonal entries, and columns summing to zero ($\mathbf{1}^\top A = 0$) so total probability is conserved.

"Fantastic!" says the linear systems engineer. "Just compute $p(t) = e^{At} p(0)$ and go home!" Hold on—how big is the matrix $A$? If you have just 5 chemical species, and each can range from 0 to 100 molecules, your state space has $101^5 \approx 10^{10}$ states. For a modest genetic circuit with 10 species, the state space explodes past astronomical sizes—and for open networks (with birth reactions $\emptyset \to X$), the lattice $\mathbb{Z}_{\ge 0}^n$ is countably **infinite**. That is the *curse of dimensionality* driving the entire approximation hierarchy in biomolecular systems theory.

Equivalently, we can describe the CTMC via its **infinitesimal generator** $\mathcal{A}$ acting on any scalar test function $f: \mathbb{Z}_{\ge 0}^n \to \mathbb{R}$:

$$(\mathcal{A}f)(x) = \sum_{j=1}^{m} \lambda_j(x)\,\big[f(x + \Delta_j) - f(x)\big]$$

By Dynkin's formula, the expectation of any observable $f(X(t))$ satisfies $\frac{d}{dt}\mathbb{E}[f(X(t))] = \mathbb{E}[(\mathcal{A}f)(X(t))]$. Keep this generator formula in your hip pocket—it is the Swiss Army knife we will use to derive exact moment dynamics, expose where deterministic ODEs mislead us, and set up convex optimization bounds.

### The Thermodynamic Limit: Deriving the Reaction-Rate Equations (RRE)

So when *are* we allowed to use ordinary differential equations? Suppose we scale up the cellular volume $V \to \infty$ while keeping concentrations $\bar{X}_V(t) \triangleq X_V(t)/V$ finite. In a larger volume, two molecules take longer to bump into each other, so classical mass-action kinetics scales the microscopic rate constants as $\kappa_j^V = k_j\,V^{1 - |\nu_j|}$, where $|\nu_j| = \sum_i \nu_{ij}$ is the reaction order (zeroth-order production scales as $V$, first-order unimolecular decay is volume-independent, and second-order bimolecular collision scales as $1/V$). Under this scaling, the propensities satisfy $\frac{1}{V}\lambda_j^V(V\bar{x}) \to \bar{\lambda}_j(\bar{x})$ as $V \to \infty$, where $\bar{\lambda}_j(\bar{x}) = k_j \prod_i \bar{x}_i^{\nu_{ij}}$.

Applying the Law of Large Numbers to the unit-rate Poisson processes inside Kurtz's random time-change representation ($\frac{1}{V}Y_j(V\tau) \to \tau$ almost surely on compact intervals) yields **Kurtz's Fluid Limit Theorem** (a Functional Law of Large Numbers): on any *finite* time horizon $[0, T]$, if $\bar{X}_V(0) \to x_0$, then

$$\sup_{t \in [0, T]} \big\|\bar{X}_V(t) - x(t)\big\| \xrightarrow{V \to \infty} 0 \quad \text{almost surely,}$$

where the deterministic concentration trajectory $x(t) \in \mathbb{R}_{\ge 0}^n$ obeys the **Reaction-Rate Equations (RRE)**:

$$\dot{x}(t) = S\,\bar{\lambda}(x(t)), \qquad x(0) = x_0$$

Notice the fine print that trips up careless engineers. Kurtz's theorem holds on **finite time intervals** $[0, T]$; over very long times ($t \to \infty$), rare stochastic jumps can still kick a finite-volume system across separatrices or even into absorbing extinction states that the deterministic ODE never sees.

Between the microscopic CME and the macroscopic RRE sit two continuous stochastic approximations that feel immediately familiar to control engineers. The first is the **Chemical Langevin Equation (CLE)**, derived by Gillespie (2000) under two "leap conditions": there must exist a timescale $\tau$ short enough that propensities barely change over $[t, t+\tau]$, yet long enough that every reaction fires many times ($\lambda_j(x)\tau \gg 1$). Replacing each Poisson firing count $\mathcal{P}(\lambda_j \tau)$ with a Gaussian $\mathcal{N}(\lambda_j \tau, \lambda_j \tau)$ yields the Itô SDE:

$$dx_i = \sum_{j=1}^{m} S_{ij}\,\lambda_j(x)\,dt + \sum_{j=1}^{m} S_{ij}\,\sqrt{\lambda_j(x)}\,dW_j(t)$$

where $W_1, \dots, W_m$ are independent standard Brownian motions. The second is the **Linear Noise Approximation (LNA)**, obtained from Kurtz's Functional Central Limit Theorem for the rescaled fluctuations $\xi_V(t) \triangleq \sqrt{V}(\bar{X}_V(t) - x(t))$. Linearizing drift and diffusion around the deterministic RRE solution $x(t)$ gives a time-varying linear Gaussian SDE whose covariance $\Sigma(t)$ obeys a continuous-time Lyapunov differential equation:

$$\dot{\Sigma} = J(x)\Sigma + \Sigma J(x)^\top + S\,\operatorname{diag}(\bar{\lambda}(x))\,S^\top, \qquad J(x) \triangleq \frac{\partial (S\bar{\lambda})}{\partial x}$$

Lyapunov equations and Itô SDEs feel like home turf—yet both approximations share a sneaky flaw. Because Gaussian diffusion is unconstrained, both CLE and LNA can wander into **negative concentrations** at low copy numbers, and LNA strictly linearizes around a single deterministic point, blinding it to global nonlinear shifts and multimodality.

---

## 1.2 Core Theoretical Results: Positivity, Broken Closures, and Hard Noise Floors

With our modeling machinery on the table, let us examine three foundational results that separate biomolecular control from classical control theory. Each answers a blunt engineering question: *Will my states stay physical? Can I trust my mean-field equations? And how quiet can feedback possibly make a noisy cell?*

### Forward Invariance on the Positive Orthant

In mechanical systems, positivity is rarely an invariant of the physics; a position or current crosses zero freely. In a chemical reaction network, a negative concentration is physical nonsense. Formally, a dynamical system $\dot{x} = f(x)$ on $\mathbb{R}^n$ is called **positive** (or **nonnegative**) if the nonnegative orthant $\mathbb{R}_{\ge 0}^n \triangleq \{x \in \mathbb{R}^n : x_i \ge 0,\; \forall i\}$ is **forward invariant** under its flow—meaning any trajectory starting in $\mathbb{R}_{\ge 0}^n$ remains in $\mathbb{R}_{\ge 0}^n$ for all $t \ge 0$.

**Theorem 1 (Essential Nonnegativity & Forward Invariance).** *Let $f: \mathbb{R}_{\ge 0}^n \to \mathbb{R}^n$ be locally Lipschitz continuous. The nonnegative orthant $\mathbb{R}_{\ge 0}^n$ is forward invariant for $\dot{x} = f(x)$ if and only if $f$ is **essentially nonnegative**:*

$$\forall i \in \{1, \dots, n\},\quad \forall x \in \mathbb{R}_{\ge 0}^n : \quad x_i = 0 \implies f_i(x) \ge 0$$

*Proof sketch:* Necessity is immediate—if $x_i = 0$ and $f_i(x) < 0$, then by continuity $\dot{x}_i(0) < 0$, so the solution leaves $\mathbb{R}_{\ge 0}^n$ instantaneously. For sufficiency, nudge the vector field slightly inward by defining $\dot{x}^\varepsilon = f(x^\varepsilon) + \varepsilon \mathbf{1}$ with $\varepsilon > 0$ and initial state $x^\varepsilon(0) = x(0) + \varepsilon \mathbf{1} \in \mathbb{R}_{>0}^n$. Suppose $x^\varepsilon(t)$ ever tried to escape the strictly positive orthant; let $t^* > 0$ be the first hitting time where some coordinate hits zero, say $x_i^\varepsilon(t^*) = 0$ while $x_j^\varepsilon(t^*) \ge 0$ for all $j$. Since $x_i^\varepsilon(t)$ approached 0 from above, we must have $\dot{x}_i^\varepsilon(t^*) \le 0$. Yet by essential nonnegativity, $\dot{x}_i^\varepsilon(t^*) = f_i(x^\varepsilon(t^*)) + \varepsilon \ge \varepsilon > 0$—a sharp contradiction. Therefore $x^\varepsilon(t) \in \mathbb{R}_{>0}^n$ for all $t \ge 0$. Taking $\varepsilon \downarrow 0$ and invoking continuous dependence of ODE solutions on parameters proves $x(t) \in \mathbb{R}_{\ge 0}^n$ for all $t \ge 0$. $\blacksquare$

Every physically valid mass-action CRN automatically satisfies Theorem 1. In $\dot{x}_i = \sum_{j=1}^m (\nu'_{ij} - \nu_{ij})\bar{\lambda}_j(x)$, the only terms that can ever be negative correspond to reactions that *consume* species $X_i$, meaning $\nu_{ij} \ge 1$. Under mass-action kinetics, every such propensity carries a factor $x_i^{\nu_{ij}}$, which vanishes identically whenever $x_i = 0$, leaving only nonnegative production terms $f_i(x) \ge 0$.

Two structural consequences of Theorem 1 matter enormously in control synthesis. First, if $\dot{x} = Ax$ is linear, essential nonnegativity holds if and only if every off-diagonal entry satisfies $a_{ij} \ge 0$ ($i \neq j$)—that is, $A$ is a **Metzler matrix**. You therefore cannot freely place negative off-diagonal feedback gains in linear chemical coordinates without violating positivity. Second, because $\dot{x}(t) \in \operatorname{Im}(S)$ at all times, any trajectory starting at $x_0$ is trapped inside the forward-invariant convex polyhedron $\mathcal{P}_{x_0} \triangleq (x_0 + \operatorname{Im}(S)) \cap \mathbb{R}_{\ge 0}^n$, called a **stoichiometric compatibility class**. Every row vector $\vartheta \in \ker(S^\top)$ defines an exact **mass conservation law** $\vartheta^\top x(t) = \vartheta^\top x_0$ (for example, total bound plus unbound promoter sites staying constant). Moreover, boundary faces where a subset of species satisfies $f_\Sigma(0, y) \equiv 0$—known as **siphons**—are themselves forward invariant, with a block lower-triangular Jacobian whose transversal block is Metzler; physically, once an autocatalytic species hits zero inside a siphon, it can never revive itself.

### The Moment-Closure Discrepancy: When Averages Stop Obeying the ODE

Here is where things get genuinely fun—and genuinely dangerous for a control engineer relying on deterministic ODEs.

Apply our infinitesimal generator $\mathcal{A}$ to the coordinate function $f(x) = x_i$. Since $(x + \Delta_j)_i - x_i = S_{ij}$, the exact ODE for the true stochastic mean $\mathbb{E}[X(t)]$ is:

$$\frac{d}{dt}\mathbb{E}[X(t)] = S\,\mathbb{E}\big[\lambda(X(t))\big]$$

Stop and stare at those brackets. The deterministic RRE says $\dot{x} = S\lambda(x)$, whereas the exact stochastic mean obeys $\frac{d}{dt}\mathbb{E}[X] = S\mathbb{E}[\lambda(X)]$. By Jensen's inequality, $\mathbb{E}[\lambda(X)] = \lambda(\mathbb{E}[X])$ holds **if and only if** all propensities $\lambda_j(x)$ are **affine** in $x$ (zeroth- and first-order reactions only). The instant your plant contains a single **bimolecular** (second-order) reaction—such as two proteins binding, dimerizing, or sequestering each other—the expectation of the product $\mathbb{E}[X_i X_k]$ no longer equals $\mathbb{E}[X_i]\mathbb{E}[X_k]$; it differs by the covariance $\operatorname{Cov}(X_i, X_k)$.

If you try to rescue the calculation by writing an ODE for the second moments $\mathbb{E}[X_i X_k]$, you immediately discover that the second-moment ODE depends on the *third* moments $\mathbb{E}[X_i X_k X_l]$, which depend on the *fourth* moments, ad infinitum. This infinite, unclosed tower of ODEs is the **moment-closure problem**.

Let us watch this happen in real time on the simplest possible nonlinear chemical network—**homodimerization** (constitutive birth plus pairwise annihilation):

$$\mathcal{R}_1 : \emptyset \xrightarrow{k_1} X, \qquad \mathcal{R}_2 : 2X \xrightarrow{k_2/2} \emptyset$$

with propensities $\lambda_1(x) = k_1$ and $\lambda_2(x) = \frac{k_2}{2}x(x - 1)$, and dimensionless parameter $\alpha \triangleq k_1 / k_2$. The deterministic RRE is $\dot{x} = k_1 - 2\left(\frac{k_2}{2}x^2\right) = k_1 - k_2 x^2$, which predicts a steady state $x_{\text{RRE}} = \sqrt{\alpha}$. By contrast, applying the exact generator $\mathcal{A}x = k_1 - k_2 x(x-1)$ at stationarity yields $0 = k_1 - k_2(m_2 - m_1)$, where $m_k \triangleq \mathbb{E}[X^k]$, so:

$$m_2 = \alpha + m_1 \implies m_1^2 + \operatorname{Var}(X) = \alpha + m_1 \implies m_1 = \sqrt{\alpha + m_1(1 - F)}$$

where $F \triangleq \operatorname{Var}(X)/m_1$ is the **Fano factor** (the variance-to-mean ratio, equal to 1 for a Poisson distribution). Look closely at that last line: because pairwise annihilation $\mathcal{R}_2$ burns through molecules quadratically faster whenever a random upward fluctuation occurs, it squeezes the distribution tighter than Poisson (specifically, the exact Fano factor stays between 0.57 and 0.75 across $\alpha \in [0.1, 100]$). That means $1 - F > 0$, forcing the true stochastic mean $m_1$ to sit **strictly higher** than the deterministic prediction $\sqrt{\alpha}$. Noise did not merely blur the steady state—it **shifted the mean** upward.

What happens when we try to truncate the infinite moment tower using standard **moment-closure approximations**? The exact stationary second-moment equation (from $\mathcal{A}x^2 = 0$) gives $m_3 = (\alpha + 1)m_1 + 2.5\alpha$. To close the system, we must approximate $m_3$ in terms of $m_1$ and $m_2$. **Normal (Zero-Cumulant) Closure** assumes zero third central moment ($\kappa_3 = 0$), setting $m_3 = 3m_1 m_2 - 2m_1^3$ and reducing stationarity to the cubic equation $2m_1^3 - 3m_1^2 + (1 - 2\alpha)m_1 + 2.5\alpha = 0$. Alternatively, **Log-Normal / Derivative-Matching Closure** (Singh & Hespanha 2007) matches time derivatives of exact moments via power laws, setting $m_3 = (m_2 / m_1)^3$.

Compare those ad-hoc closures against the convex rescue offered by **Semidefinite Programming (SDP) Moment Bounds** (Ghusinga, Vargas-Garcia, Lamperski, & Singh 2017; Kuntz et al. 2017). Instead of *guessing* a fake distribution, we enforce the mathematically exact positivity condition that for any polynomial $q(x) = c_0 + c_1 x + \dots + c_d x^d$, both $\mathbb{E}[q(X)^2] \ge 0$ and $\mathbb{E}[X\,q(X)^2] \ge 0$ (since $X \ge 0$). Those two inequalities are equivalent to positive semidefiniteness of the **Hankel** and **shifted Hankel (Stieltjes)** moment matrices:

$$H_0^{(d)} = \begin{bmatrix} 1 & m_1 & \cdots & m_d \\ m_1 & m_2 & \cdots & m_{d+1} \\ \vdots & \vdots & \ddots & \vdots \\ m_d & m_{d+1} & \cdots & m_{2d} \end{bmatrix} \succeq 0, \qquad H_1^{(d)} = \begin{bmatrix} m_1 & m_2 & \cdots & m_{d+1} \\ m_2 & m_3 & \cdots & m_{d+2} \\ \vdots & \vdots & \ddots & \vdots \\ m_{d+1} & m_{d+2} & \cdots & m_{2d+1} \end{bmatrix} \succeq 0$$

> **Figure 1.2 Data Summary — Homodimerization Benchmark (Exact CME vs. RRE, Moment Closures, and SDP Bounds)**
>
> *Top Panel: Steady-State Mean Predictions Across Copy-Number Parameter alpha = k1/k2*
>
> | alpha | Deterministic RRE | Exact CME Mean | Exact Fano Factor | Derivative-Matching | Normal Closure |
> | :--- | :--- | :--- | :--- | :--- | :--- |
> | 0.1 | 0.316 (-46.8%) | 0.594 | 0.574 | 0.987 (+66.2%) | 0.907 (+52.7%) |
> | 0.5 | 0.707 (-20.4%) | 0.888 | 0.675 | 1.144 (+28.8%) | No real positive root |
> | 1.0 | 1.000 (-13.6%) | 1.158 | 0.705 | 1.361 (+17.5%) | No real positive root |
> | 2.0 | 1.414 (-9.4%) | 1.560 | 0.722 | 1.717 (+10.1%) | No real positive root |
> | 4.0 | 2.000 (-6.5%) | 2.138 | 0.732 | 2.258 (+5.6%) | 2.000 (-6.5%) |
> | 9.0 | 3.000 (-4.3%) | 3.134 | 0.739 | 3.219 (+2.7%) | 3.075 (-1.9%) |
> | 25.0 | 5.000 (-2.5%) | 5.130 | 0.743 | 5.185 (+1.1%) | 5.102 (-0.5%) |
> | 100.0 | 10.000 (-1.3%) | 10.127 | 0.747 | 10.157 (+0.3%) | 10.115 (-0.1%) |
>
> *Bottom Panel: Hankel/Stieltjes SDP Relaxation Convergence at alpha = 4.0 (RRE = 2.0000, Exact CME = 2.1385)*
>
> | Relaxation Order | Matrix Constraints | Lower Bound on E[X] | Upper Bound on E[X] | Certifies E[X] > RRE? |
> | :--- | :--- | :--- | :--- | :--- |
> | Order 1 | H0 (2x2) >= 0 | 0.5000 | 2.5615 | No |
> | Order 1.5 | H0, H1 (2x2) >= 0 | 1.7656 | 2.5615 | No |
> | Order 2 | H0 (3x3), H1 (2x2) >= 0 | 1.7656 | 2.2318 | No |
> | Order 2.5 | H0, H1 (3x3) >= 0 | 2.0473 | 2.2318 | **Yes** |

Look at what the benchmark reveals. Not only does the deterministic RRE underestimate the mean by 46.8% at $\alpha = 0.1$, but Normal closure—probably the first approximation any engineer would reach for—**ceases to have any real positive steady state at all** across $\alpha \in [0.5, 2.5]$ (and at $\alpha = 4.0$, it generates a spurious root at $m_1 = 1.351$ alongside $m_1 = 2.000$, inflating the variance to 2.000 instead of the exact 1.565). Schnoerr, Sanguinetti, and Grima (2014, 2015) systematically cataloged these pathological breakdowns across biochemical motifs, showing that ad-hoc moment closures routinely yield negative variances, spurious oscillations, or nonexistent equilibria.

Even more dramatic failures occur in bistable switches such as the **Schlögl model** ($2X \rightleftharpoons 3X$, $\emptyset \rightleftharpoons X$). Consider a switch tuned with rate constants $c_1 = 0.056$, $c_2 = 0.0012$, $c_3 = 7.2$, and $c_4 = 0.98$, whose deterministic ODE has two stable equilibria at $x = 10$ and $x = 90$ separated by an unstable saddle at $x = 40$. In the exact CME, random jumps shuttle trajectories back and forth across the saddle, producing a **bimodal** stationary distribution with modes at $x = 8$ and $x = 86$: 92.1% of probability sits in the low basin ($x < 40$) and 7.9% in the high basin ($x \ge 40$), yielding a population mean $\mathbb{E}[X] = 16.24$ and standard deviation 20.26. A deterministic ODE initialized near $x = 90$ stays trapped there forever, missing stochastic switching entirely, while low-order moment closures smear both peaks into a unimodal approximation centered where almost no real cell resides.

By contrast, look at the SDP hierarchy at $\alpha = 4.0$. Because *all* higher moments $m_2, m_3, m_4, m_5$ of homodimerization are exact affine functions of the single scalar $m_1$, imposing $H_0 \succeq 0$ and $H_1 \succeq 0$ collapses into a tiny convex program. At Order 1.5, two 2 × 2 determinants already bracket $m_1$ analytically inside $[1.7656, 2.5615]$; by Order 2.5 (just two 3 × 3 matrices), the feasible interval narrows to $[2.0473, 2.2318]$, **rigorously proving** that $\mathbb{E}[X] > 2.0000 = x_{\text{RRE}}$ without ever solving the infinite-dimensional CME or guessing a probability distribution.

### Intrinsic Variance Limits: Bursting Noise and the Quartic-Root Wall

Every control engineer eventually asks the same defiant question: *"Okay, cells are noisy. Big deal—I'll just wrap a high-gain negative feedback loop around my protein and crush the variance down to zero!"*

Wait a second. Can you? Let us check two harsh realities: first, what open-loop biological noise actually looks like, and second, the absolute information-theoretic floor that **no** molecular feedback controller—not even an omniscient Maxwell's demon—can cross.

Even without feedback, protein expression is a **two-stage cascade**: a gene transcribes mRNA ($M$) at rate $k_m$, mRNA decays at rate $\gamma_m$, each mRNA is translated repeatedly into protein ($P$) at rate $k_p$, and protein decays at rate $\gamma_p$:

$$\emptyset \xrightarrow{k_m} M, \qquad M \xrightarrow{\gamma_m} \emptyset, \qquad M \xrightarrow{k_p} M + P, \qquad P \xrightarrow{\gamma_p} \emptyset$$

Because every propensity here is affine, the exact moment equations close without approximation. As derived in full in Exercise 2, mRNA is a textbook Poisson process with $\mu_M = k_m / \gamma_m$ and Fano factor $F_M = 1$. Protein, however, inherits upstream mRNA fluctuations amplified by the **translational burst size** $b \triangleq k_p / \gamma_m$ (the average number of proteins stamped out by a single mRNA copy before that mRNA degrades):

$$\mu_P = \frac{k_m k_p}{\gamma_m \gamma_p}, \qquad F_P \triangleq \frac{\operatorname{Var}(P)}{\mu_P} = 1 + \frac{k_p}{\gamma_m + \gamma_p} = 1 + \frac{b}{1 + \gamma_p / \gamma_m}$$

Plug in realistic bacterial rates ($k_m = 2.0$, $\gamma_m = 0.2$, $k_p = 4.0$, and $\gamma_p = 0.02$ min⁻¹, giving $b = 20$ proteins per mRNA). The cell averages a seemingly comfortable $\mu_P = 2{,}000$ proteins, for which a naive Poisson guess would predict tiny fluctuations: coefficient of variation $\text{CV}_{\text{Poisson}} = 1/\sqrt{2000} \approx$ 2.24%. In reality, because mRNA averages only $\mu_M = 10$ copies and each random mRNA birth triggers a burst of 20 proteins, the exact protein Fano factor jumps to $F_P = 19.18$, pushing $\text{CV}_P$ up to 9.79%—more than 4.3 times noisier than Poisson.

Now let us fight back with feedback. In a landmark 2010 *Nature* paper, Ioannis Lestas, Glenn Vinnicombe, and Johan Paulsson asked a sharp control-theoretic question: suppose we want to suppress fluctuations in species $X_1$ (average lifetime $\tau_1$, average copy number $N_1 = \langle x_1 \rangle$), and our feedback controller can only *observe* $X_1$ indirectly through a signaling species $X_2$ born at rate $f(x_1)$:

$$x_1 \xrightarrow{u(x_2(-\infty, t))} x_1 + 1, \qquad x_1 \xrightarrow{x_1 / \tau_1} x_1 - 1, \qquad x_2 \xrightarrow{f(x_1)} x_2 + 1$$

Hand the controller infinite computational power—an idealized "control demon" allowed to pick *any* causal birth rate $u$ based on the entire past history of $X_2$. Why can this demon still not drive $\operatorname{Var}(X_1)$ to zero?

Think like Claude Shannon and Hendrik Bode rolled into one. The signaling species $X_2$ acts as a **noisy Poisson point-process channel** carrying measurements of $X_1$—just like trying to stabilize the brightness of a flickering candle when your only sensor counts individual photons arriving at random times. If the candle never flickered, you could count photons for an hour and measure its brightness to arbitrary precision. Because $X_1$ fluctuates spontaneously on its lifetime $\tau_1$, past $X_2$ counts steadily lose relevance. Worse still, there is a wicked paradox: the better your feedback controller gets at shrinking $\operatorname{Var}(X_1)$, the narrower the dynamic range of the signaling rate $f(x_1)$ becomes—which *shrinks* the Shannon mutual information transmitted across the Poisson channel. Combining Pinsker's nonanticipatory $\epsilon$-entropy (which bounds real-time estimation error by channel capacity) with the fact that feedback cannot increase the capacity of this molecular channel, Lestas, Vinnicombe, and Paulsson established an inescapable lower bound:

**Theorem 2 (Lestas–Vinnicombe–Paulsson Quartic-Root Limit).** *For linear signaling $f(x_1) = \alpha x_1$ generating an average of $N_2 = \alpha \langle x_1 \rangle \tau_1$ signaling events per lifetime $\tau_1$ of $X_1$, no causal feedback controller can push the relative variance of $X_1$ below:*

$$\frac{\sigma_1^2}{\langle x_1 \rangle^2} \ge \frac{1}{N_1} \cdot \frac{2}{1 + \sqrt{1 + 4\,\dfrac{N_2}{N_1}}} \approx \begin{cases} \dfrac{1}{N_1}, & N_2 \ll N_1 \\[1.2ex] \dfrac{1}{\sqrt{N_1 N_2}}, & N_2 \gg N_1 \end{cases}$$

Taking the square root of the high-signaling regime reveals a punishing **quartic root** ($1/4$ power):

$$\frac{\sigma_1}{\langle x_1 \rangle} \ge (N_1 N_2)^{-1/4} \propto \left(\frac{N_2}{N_1}\right)^{-1/4}$$

You do not get $1/N_2$ scaling, nor even the $1/\sqrt{N_2}$ you might expect from averaging independent samples—you lose a second square root because reducing variance starves your own sensor of signal-to-noise ratio. Inverting Theorem 2 exactly shows that to suppress the relative standard deviation by a factor $s < 1$ relative to an uncontrolled Poisson baseline ($\sigma_1 / \sigma_{\text{Poisson}} = s$), the cell must pay at least:

$$\frac{N_2}{N_1} \ge \frac{1}{s^4} - \frac{1}{s^2}$$

signaling events per controlled molecule. In real cells the wall is steeper still: if signaling molecules $X_2$ are synthesized in bursts of average size $b_2$, an entire burst counts as only *one* independent Shannon event, dividing effective signaling events by $b_2$; and across an $n$-step linear signaling cascade, total signaling events must satisfy $N_{\text{tot}} \ge n^2 N_{\text{eff}}$.

> **Figure 1.3 Data Summary — Cutting Molecular Noise by 10x Demands Nearly 10,000x More Signaling Events**
>
> *Exact Lestas–Vinnicombe–Paulsson milestones (no causal feedback controller can fall below these minimum signaling ratios; regions below the -1/4 curve are physically forbidden by Shannon channel capacity):*
>
> | Target Noise Reduction | Normalized Noise Ratio (sigma_1 / sigma_Poisson) | Minimum Signaling Ratio (N2 / N1) | Naive sqrt(N) Intuition |
> | :--- | :--- | :--- | :--- |
> | 2x quieter | 0.50 | 12x | 3x |
> | 5x quieter | 0.20 | 600x | 24x |
> | 10x quieter | 0.10 | 9,900x | 99x |

This is biology's analogue of Bode's sensitivity integral: you cannot crush molecular noise for free. If you want ultra-tight regulation in a living cell, you must either raise baseline copy numbers $N_1$ or pay an enormous signaling tax $N_2$—which brings us directly to the physical hardware of the cell.

---

## 1.3 Biomolecular Realization: The Cell's Hardware, Hidden Wires, and How to Subtract

If you have never taken a biology class, do not panic. You do not need to memorize Latin names of enzymes to understand how a cell implements control operators. From a systems-engineering perspective, the "Central Dogma of Molecular Biology" is just a **two-stage nonlinear actuator** running off a shared power bus.

### Transcriptional and Translational Actuation

Think of a gene as a programmable four-stage factory line:

1. **DNA Promoter (The Input Valve):** A stretch of DNA sitting upstream of a gene contains binding sites for regulatory proteins called **transcription factors (TFs)**. An *activator* binds the promoter and helps recruit **RNA Polymerase (RNAP)**—the molecular copy machine—turning transcription on. A *repressor* physically blocks RNAP, turning transcription off. Because binding saturates once promoter sites are full, the static input-output nonlinearity takes the form of a **Hill function**:
   $$H_{\text{act}}(u) = \frac{(u/K)^n}{1 + (u/K)^n}, \qquad H_{\text{rep}}(u) = \frac{1}{1 + (u/K)^n}$$
   where $K$ is the dissociation constant (half-activation threshold) and $n$ is the Hill coefficient (cooperativity, setting how steep the switch is). To a control engineer, a promoter is simply a monotone, bounded actuator saturating cleanly between 0 and 1.
2. **Transcription (Fast Stage):** RNAP reads the DNA blueprint and prints disposable copies called **messenger RNA (mRNA)**.
3. **Translation (Slow Integrator/Amplifier Stage):** Cellular assembly machines called **ribosomes** grab each mRNA tape and stitch amino acids into functional **proteins**. Multiple ribosomes can read one mRNA simultaneously, providing high DC gain (the translational burst size $b$ we analyzed above).
4. **Decay and Dilution (Passive Leakage):** Proteins are cleared either by active enzymatic chopping (**proteolysis**) or simply by **dilution** as the cell grows and divides. In fast-dividing bacteria, growth dilution dominates the decay of stable proteins; in slower-dividing mammalian cells, active degradation dominates.

On paper, this looks like a textbook cascade: Transcription Factor $U \to$ Promoter Hill Valve $\to$ mRNA $\to$ Protein $Y$. Yet remember our opening warning: inside a real cell, **three physical realities** break clean block-diagram intuition—downstream binding sites load upstream signals (**retroactivity**), independent genes fight over the same finite pool of RNAP and ribosomes (**resource competition**), and computing $r - y$ without negative concentrations requires destroying molecules in one-to-one pairs (**stoichiometric sequestration**).

### Retroactivity: Nonzero Output Impedance in Genetic Circuits

In electronics, hooking a heavy resistive load onto a voltage source with nonzero output impedance causes the source voltage to sag and slows its RC time constant. Domitilla Del Vecchio, Alexander Ninfa, and Eduardo Sontag (2008) showed that genetic modules suffer the exact same non-modularity, which they named **retroactivity**.

Suppose an upstream module produces a transcription factor $X$ at rate $k(t)$ with degradation rate $\gamma$: in isolation, $\dot{x} = k(t) - \gamma x$. Now connect a downstream gene whose promoter has $P_t$ binding sites that reversibly capture $X$ with dissociation constant $K_d$ (assuming binding is much faster than protein synthesis and decay, and bound complexes do not degrade). Under singular-perturbation reduction, the bound complex behaves like a molecular capacitor absorbing and releasing $X$ whenever $x(t)$ tries to move. The apparent dynamics of free $X$ slow down to $\dot{x} = (1 - R_d(x))(k(t) - \gamma x)$, where the dimensionless **retroactivity** $R_d \in [0, 1)$ is:

$$R_d(x) = \frac{\gamma - \gamma_{\text{apparent}}}{\gamma} = \frac{1}{1 + \dfrac{(1 + x / K_d)^2}{P_t / K_d}}$$

Look at the control implications of that formula. Because $(1 - R_d)$ factors out when $k(t) - \gamma x = 0$, retroactivity often leaves steady states untouched—lulling naive designers into thinking their modules are nicely decoupled. Dynamically, however, $R_d$ **shifts the linearized poles toward lower frequency**, shrinking closed-loop bandwidth and eroding phase margin (potentially destabilizing an oscillator or feedback circuit). Retroactivity becomes severe whenever downstream promoter binding sites $P_t$ are comparable to or larger than $K_d$ and $x$ (high binding affinity or high-copy plasmids), though allowing bound transcription factors to degrade at rate $\gamma_b$ attenuates the loading factor by $(1 - \gamma_b/\gamma)$. Just as electronics uses unity-gain buffer amplifiers, biology mitigates retroactivity with fast-timescale **insulation devices** such as high-gain phosphorylation–dephosphorylation cycles.

### Shared Resource Competition: The Hidden Common Denominator

Even if two genetic modules never bind each other's proteins—zero direct wires on your block diagram—they remain coupled through the cell's shared power supply: finite pools of **RNAPs** and **ribosomes**.

Qian, Huang, Jiménez, and Del Vecchio (2017) derived the clean mathematical signature of this competition. Enforcing conservation of total RNAP and total ribosomes across $N$ competing genetic nodes introduces a **common denominator** into every node's effective production rate:

$$G_i(x) = \frac{\alpha_i F_i(x)}{1 + \sum_{k=1}^{N} J_k F_k(x)}$$

Here $F_k(x) \in [0, 1]$ is node $k$'s promoter activation, and $J_k \ge 0$ is node $k$'s dimensionless **resource demand coefficient**, which rises with plasmid copy number, mRNA abundance, and ribosome-binding affinity. Similarly, in closed-loop resource models, free resource concentration obeys $r = R_{\text{tot}} / (1 + w_{p1} x + x^\top w_{p2} x + \dots)$.

Check the off-diagonal Jacobian entry $\frac{\partial G_i}{\partial x_j}$: because every node sits inside the denominator of every other node, turning up Gene 1 drains ribosomes away from Gene 2, creating **hidden inhibitory cross-talk** between nominally independent modules. In a three-node activation cascade ($X_1 \to X_2 \to X_3$), Qian et al. showed that if node 2's resource demand $J_2$ is large enough, increasing the upstream activator input $I_1$ can bend the dose-response curve of $X_3$ into a biphasic hump—or even make $X_3$ decrease monotonically—literally flipping the sign of your plant's DC gain. At the whole-cell level, proteome allocation growth laws (Scott et al.) tie the ribosomal proteome fraction $\phi_R$ directly to cellular growth rate $\lambda$: if a synthetic controller monopolizes ribosomes, the cell grows slower, altering the dilution rate of *every* species in the plant.

### The Physical Subtraction Problem and Stoichiometric Sequestration

Now we arrive at the deepest architectural puzzle in Chapter 1. Every feedback controller in your textbook begins with one tiny summing junction:

$$e(t) = r(t) - y(t)$$

How do you compute $r - y$ inside a cell when every signal lives on $\mathbb{R}_{\ge 0}$? You cannot synthesize $-y$ molecules and pour them into a beaker of $r$ molecules.

Systems biologists and control theorists resolved this constraint through **stoichiometric annihilation (sequestration)**. One general approach, **dual-rail encoding** (Oishi and Klavins), splits every signed signal $p \in \mathbb{R}$ into the difference of two nonnegative chemical species, $p = x^+ - x^-$, coupled by a fast mutual annihilation reaction $X^+ + X^- \xrightarrow{\eta} \emptyset$. Positive errors generate $X^+$, negative errors generate $X^-$, and whenever both coexist they neutralize one another in one-to-one pairs.

A far more compact architecture for living cells—**antithetic sequestration** (Briat, Gupta, & Khammash 2016; Filo, Gupta, & Khammash 2024)—uses a dedicated two-species controller pair $(Z_1, Z_2)$ where $Z_1$ is produced at a reference rate $\mu$ (encoding $r$), $Z_2$ is produced proportionally to the plant output $\theta y$ (encoding sensing of $y$), and the two physically bind and mutually inactivate each other at a fast sequestration rate $\eta$:

$$\emptyset \xrightarrow{\mu} Z_1, \qquad Y \xrightarrow{\theta} Y + Z_2, \qquad Z_1 + Z_2 \xrightarrow{\eta} \emptyset$$

Writing general production/consumption rates $W_1, W_2$ in the Filo–Gupta–Khammash notation gives the deterministic dynamics:

$$\dot{z}_1^{(\eta)} = W_1(x, z_1^{(\eta)}, z_2^{(\eta)}) - \eta z_1^{(\eta)} z_2^{(\eta)}, \qquad \dot{z}_2^{(\eta)} = W_2(x, z_1^{(\eta)}, z_2^{(\eta)}) - \eta z_1^{(\eta)} z_2^{(\eta)}$$

Define the virtual signed coordinate $z \triangleq z_1^{(\eta)} - z_2^{(\eta)}$ and subtract the second ODE from the first. The bilinear sequestration term $-\eta z_1 z_2$ cancels *identically*, leaving pure linear subtraction and exact integral action:

$$\dot{z} = W_1 - W_2 = \mu - \theta y \implies z(t) = z(0) + \theta \int_0^t \left(\frac{\mu}{\theta} - y(\tau)\right) d\tau$$

In the **strong sequestration limit** ($\eta \to \infty$), Filo, Gupta, and Khammash (2024) proved that at least one species vanishes at every instant ($\min(z_1, z_2) = 0$), collapsing the 2D controller onto a 1D reduced coordinate where $z_1 = z^+ \triangleq \max(z, 0)$ and $z_2 = z^- \triangleq \max(-z, 0)$. Physically, living cells implement $Z_1 + Z_2 \xrightarrow{\eta} \emptyset$ using complementary molecular pairs that lock together tightly and inactivate each other—such as **sigma and anti-sigma proteins**, **split inteins**, or **sense/antisense RNA strands** that hybridize into an inert duplex.

Notice the control catch built right into $z_1 = \max(z, 0)$: because the plant actuator can only read the nonnegative species $z_1 \ge 0$, driving $z$ negative (excess $Z_2$) slams actuation against a hard zero floor. Just like an actuator-saturated PID loop in aerospace, prolonged saturation causes **integral windup**, demanding biomolecular anti-windup topologies—such as conditional/leaky integration or reference conditioning—to preserve crisp transient performance. Chapters 2 and 3 develop the full closed-loop theory of this motif; for now, hold onto the physical insight that subtraction on the positive orthant is *molecular annihilation*.

---

## 1.4 Control & Optimization Trade-offs: Slew Rates, Metabolic Tax, and Model Fidelity

Every seasoned control engineer thinks in trade-offs—bandwidth versus noise amplification, effort versus tracking error, model fidelity versus tractability. Living cells sharpen each of those trade-offs into a razor's edge.

### Asymmetric Slew Rates: Fast Gas Pedal, Weak Brakes

Step a reference setpoint up and then step it back down. In a DC motor, reversing current gives symmetric rise and fall times. Inside a cell, the gas pedal and the brakes are entirely different physical machines. Turning a protein *up* is governed by promoter strength, transcription/translation speed, and free ribosomes—you can accelerate production until ribosome saturation activates the $1/(1 + \sum J_k F_k)$ resource penalty. Turning a protein *down*, however, is stubbornly asymmetric: even if you slam the promoter shut ($u = 0$), stable proteins linger until cell division dilutes them by half each generation (and in slow-dividing or non-dividing mammalian cells, decay can take hours or days).

Synthetic biologists can bolt on active brakes by fusing an 11-amino-acid C-terminal **ssrA degradation tag** onto the target protein. That tag flags the protein for rapid, ATP-dependent chopping by the cell's **ClpXP** (and ClpAP) protease complexes. Yet active proteolysis is far from a free lunch. An exponentially growing *E. coli* cell carries only about 546–916 copies of ClpX6 and 630–865 copies of ClpP14—dropping to just 166–205 and 288–312 copies in stationary phase. Overproduce ssrA-tagged proteins and you saturate ClpXP into **proteolytic queues**, turning clean first-order linear decay $\gamma x$ into nonlinear saturation where unrelated tagged proteins back up behind one another in a cellular traffic jam—all while burning ATP both to synthesize the protein and to shred it right back down.

### The Metabolic Cost–Precision Frontier

Combining Sections 1.2 and 1.3 exposes a tightly coupled optimization frontier. Cutting intrinsic molecular noise by 10x runs straight into the Lestas–Vinnicombe–Paulsson quartic-root wall, demanding at least 9,900x more signaling birth events per controlled molecule. Speeding up downward slew rates burns ATP and clogs ClpXP proteases. Every extra controller protein or signaling transcript consumes finite RNAP and ribosomes, inflating resource demand $J_k$, starving native host genes, slowing cellular growth, and—over evolutionary timescales—creating relentless selective pressure for mutations that disable the synthetic circuit. Inside a living cell, **control effort is metabolic fitness**.

### Model Fidelity vs. Computational Tractability

Finally, you face a daily modeling decision: *which abstraction of the cell should you actually compute with?* Picking too crude a model invites deterministic delusions; picking too exact a model stalls on the curse of dimensionality. The table below maps the six core modeling paradigms across the fidelity–tractability frontier.

| Modeling Paradigm | Mathematical Object | Captures Low-Copy Noise & Positivity? | Captures Mean Shifts & Bimodality? | Computational Scaling & Main Bottleneck | Best Engineering Use Case |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Exact CME / Finite State Projection (FSP)** | Truncated linear ODE dp_J/dt = A_J p_J on finite subset J | **Yes** (exact discrete probability on J) | **Yes** (with certified L1 error <= epsilon) | Exponential in species count n (curse of dimensionality) | Low-dimensional motifs (n <= 4), rare-event switching rates, ground-truth validation |
| **Gillespie SSA (Exact Monte Carlo)** | Exact CTMC sample paths via next-reaction density | **Yes** (exact discrete jumps, strictly >= 0) | **Yes** (empirically across ensemble runs) | Scales with total reaction firings; O(1/sqrt(M)) sampling error (>10^6 runs still leave large rare-event error) | Simulating medium-to-large circuits, verifying closed-loop stochastic robustness |
| **SDP Moment Bounds (Hankel/Stieltjes)** | Convex semidefinite program over polynomial moments | **Yes** (enforces positivity via H0, H1 >= 0) | **Rigorous bounds** on moments (not full PDF) | Polynomial in moments, grows rapidly with n and relaxation order d | Certifying steady-state bounds without guessing a closure |
| **Moment-Closure Approximations (Normal, DM/LN)** | Closed nonlinear ODEs for moments up to order K | **Partial** (ad-hoc; can yield negative variance or no root) | **Unreliable** (often misses bimodality or breaks down) | Very fast ODE integration | Rapid parameter sweeps *only* after validation against SSA or FSP |
| **Chemical Langevin (CLE) & LNA** | Continuous Itô SDE (CLE) or Lyapunov ODE (LNA) | **Approximate** (can wander negative at low counts) | **CLE:** partial; **LNA:** no (local Gaussian around RRE) | Fast (CLE) to instantaneous (LNA matrix Lyapunov equation) | Intermediate-to-high copy numbers, frequency-domain noise shaping |
| **Reaction-Rate Equations (RRE)** | Deterministic nonlinear ODE dx/dt = S * lambda(x) | **No** (zero variance; fluid limit V -> infinity) | **No** (blind to stochastic shifts & switching) | Instantaneous; supports full nonlinear control & bifurcation tools | Initial architecture synthesis, stability/root-locus design, resource coupling |

Pause for a moment on the **Finite State Projection (FSP)** algorithm introduced by Brian Munsky and Mustafa Khammash (2006), because it is a gem of applied control mathematics. Instead of surrendering to the infinite-dimensional CME $\dot{p} = Ap$ (assuming a standard non-explosive Markov process), Munsky and Khammash project the lattice onto a finite subset $J$ and lump the entire infinite complement $J'$ into a single absorbing "sink" state. The truncated generator $A_J$ is simply the principal submatrix of $A$ indexed by $J$—retaining all outflows *into* the sink along its diagonal so probability leaks away whenever trajectories exit $J$. Because $A$ is Metzler, Munsky and Khammash proved two crisp guarantees:

1. **Monotonicity:** Expanding $J_1 \subset J_2$ strictly increases the projected probability vector elementwise: $0 \le P^{\text{FSP}}_{J_1}(t_f) \le [P^{\text{FSP}}_{J_2}(t_f)]_{J_1} \le P_{J_1}(t_f)$.
2. **Exact Accuracy Certificate:** If the probability mass remaining inside $J$ at final time $t_f$ satisfies $\mathbf{1}^\top \exp(A_J t_f) P_J(0) \ge 1 - \epsilon$, then the **exact $L_1$ error** between the FSP approximation and the true infinite-dimensional CME solution is guaranteed to be at most $\epsilon$:
   $$\big\|P(t_f) - P^{\text{FSP}}_J(t_f)\big\|_1 \le 1 - \mathbf{1}^\top P^{\text{FSP}}_J(t_f) \le \epsilon$$

Watch this certificate in action on a canonical birth-death process ($\emptyset \xrightarrow{k=5} X$, $X \xrightarrow{\gamma=1} \emptyset$, starting from $X(0) = 0$ and evaluated at $t_f = 5$):

> **Figure 1.4 Data Summary — Finite State Projection Error Convergence (Birth-Death Benchmark)**
>
> | Truncation Cutoff J | Finite States (J + 1) | Conserved Mass (1^T P_FSP) | FSP Error Certificate (1 - 1^T P_FSP) | Exact True L1 Error |
> | :--- | :--- | :--- | :--- | :--- |
> | 8 | 9 | 0.580700 | 4.193e-1 | 4.193e-1 |
> | 12 | 13 | 0.974937 | 2.506e-2 | 2.506e-2 |
> | 16 | 17 | 0.999648 | 3.519e-4 | 3.519e-4 |
> | 20 | 21 | 0.999998 | 1.783e-6 | 1.783e-6 |

At $J = 20$—a tiny 21 × 21 matrix exponential your laptop evaluates in microseconds—FSP hands you an ironclad certificate that total $L_1$ distribution error is below 1.78 × 10⁻⁶. Given $O(1/\sqrt{M})$ Monte Carlo sampling error, reaching that same distribution resolution via Gillespie SSA would demand on the order of 10¹¹–10¹² simulated trajectories.

---

## 1.5 Computational and Analytical Exercises (with Full Solutions)

Reading control theory without pushing a pencil and running code is like reading a manual about swimming. Work through these four exercises—they test every pillar of Chapter 1, from positivity proofs and generator algebra to Gillespie SSA, convex SDP moment bounds, and FSP certificates.

### Exercise 1: Forward Invariance, Mass Conservation, and Illegal Linear Feedback (Analytical)

Consider a simplified reversible transcription-factor binding module where a protein $X$ binds a promoter $P$ to form an active complex $C$, while $X$ is synthesized at a constant basal rate $u \ge 0$ and decays at rate $\gamma > 0$:

$$\mathcal{R}_1 : \emptyset \xrightarrow{u} X, \qquad \mathcal{R}_2 : X \xrightarrow{\gamma} \emptyset, \qquad \mathcal{R}_3 : X + P \xrightarrow{k_{\text{on}}} C, \qquad \mathcal{R}_4 : C \xrightarrow{k_{\text{off}}} X + P$$

1. Write the stoichiometric matrix $S \in \mathbb{Z}^{3 \times 4}$, the mass-action propensity vector $\bar{\lambda}(x, p, c)$, and the deterministic RRE $\dot{z} = S\bar{\lambda}(z)$ for $z = (x, p, c)^\top$.
2. Find a basis for $\ker(S^\top)$ and state the resulting mass conservation law and stoichiometric compatibility class.
3. Prove using Theorem 1 (essential nonnegativity) that $\mathbb{R}_{\ge 0}^3$ is forward invariant.
4. Suppose an engineer tries to regulate $X$ to a reference $r > 0$ using textbook linear proportional feedback $u = K(r - x)$ with $K > 0$. Show explicitly where physical realizability and forward invariance break down, and explain how a Hill-function repressive promoter $u = u_{\max}/(1 + (x/K_d)^n)$ repairs them.

#### Solution to Exercise 1

1. **Stoichiometric Matrix and RRE:** Ordering species as $(X, P, C)^\top$ and reactions as $(\mathcal{R}_1, \mathcal{R}_2, \mathcal{R}_3, \mathcal{R}_4)$, the net update columns are $\Delta_1 = (1,0,0)^\top$, $\Delta_2 = (-1,0,0)^\top$, $\Delta_3 = (-1,-1,1)^\top$, and $\Delta_4 = (1,1,-1)^\top$:
   $$S = \begin{bmatrix} 1 & -1 & -1 & 1 \\ 0 & 0 & -1 & 1 \\ 0 & 0 & 1 & -1 \end{bmatrix}, \qquad \bar{\lambda}(z) = \begin{bmatrix} u \\ \gamma x \\ k_{\text{on}} x p \\ k_{\text{off}} c \end{bmatrix}$$
   Multiplying $\dot{z} = S\bar{\lambda}(z)$ gives the deterministic RRE:
   $$\dot{x} = u - \gamma x - k_{\text{on}} x p + k_{\text{off}} c, \qquad \dot{p} = -k_{\text{on}} x p + k_{\text{off}} c, \qquad \dot{c} = k_{\text{on}} x p - k_{\text{off}} c$$

2. **Conservation Law:** Solving $\vartheta^\top S = 0$ for $\vartheta = (\vartheta_1, \vartheta_2, \vartheta_3)^\top$ forces $\vartheta_1 = 0$ (from columns 1 and 2) and $-\vartheta_2 + \vartheta_3 = 0$ (from columns 3 and 4). Thus $\ker(S^\top) = \operatorname{span}\{(0, 1, 1)^\top\}$, yielding the exact promoter conservation law $p(t) + c(t) = p(0) + c(0) \triangleq P_{\text{tot}}$. Every trajectory starting at $z_0 \in \mathbb{R}_{\ge 0}^3$ remains confined to the stoichiometric compatibility class $\mathcal{P}_{z_0} = \{(x, p, c) \in \mathbb{R}_{\ge 0}^3 : p + c = P_{\text{tot}}\}$.

3. **Forward Invariance Proof:** Check essential nonnegativity on each boundary face of $\mathbb{R}_{\ge 0}^3$. On $x = 0$ (with $p, c \ge 0$), $f_1(0, p, c) = u + k_{\text{off}} c \ge 0$ since $u, k_{\text{off}}, c \ge 0$. On $p = 0$ (with $x, c \ge 0$), $f_2(x, 0, c) = k_{\text{off}} c \ge 0$. On $c = 0$ (with $x, p \ge 0$), $f_3(x, p, 0) = k_{\text{on}} x p \ge 0$. Because the vector field is polynomial (hence locally Lipschitz on $\mathbb{R}_{\ge 0}^3$) and satisfies $z_i = 0 \implies f_i(z) \ge 0$ for all $i$, Theorem 1 guarantees forward invariance of $\mathbb{R}_{\ge 0}^3$.

4. **Failure of Linear Feedback vs. Hill Repression:** Substituting $u = K(r - x)$ gives $u < 0$ whenever $x > r$, meaning reaction $\mathcal{R}_1$ acquires a **negative propensity**—physically impossible because a promoter cannot run backward and vacuum proteins out of the cell. Worse yet, if $u = K(r - y)$ is driven by a downstream species $y > r$ while $x = 0$ and $c = 0$, then $f_1(0, p, 0) = K(r - y) < 0$, directly violating essential nonnegativity and pushing $x(t)$ negative. By contrast, a repressive Hill promoter $u(x) = u_{\max} / (1 + (x/K_d)^n)$ stays strictly positive ($0 < u(x) \le u_{\max}$) for all $x \ge 0$, preserving nonnegative propensities and essential nonnegativity across $\mathbb{R}_{\ge 0}^3$.

---

### Exercise 2: Two-Stage Gene Expression and Exact Gillespie SSA (Analytical + Python)

Consider the canonical two-stage gene expression CRN:

$$\emptyset \xrightarrow{k_m} M, \qquad M \xrightarrow{\gamma_m} \emptyset, \qquad M \xrightarrow{k_p} M + P, \qquad P \xrightarrow{\gamma_p} \emptyset$$

1. Using the infinitesimal generator $\mathcal{A}$, derive exact closed-form stationary expressions for $\mathbb{E}[M]$, $\operatorname{Var}(M)$, $\mathbb{E}[P]$, $\operatorname{Cov}(M, P)$, $\operatorname{Var}(P)$, and the protein Fano factor $F_P = \operatorname{Var}(P)/\mathbb{E}[P]$.
2. Evaluate these exact statistics for $k_m = 2.0$, $\gamma_m = 0.2$, $k_p = 4.0$, and $\gamma_p = 0.02$ min⁻¹, and compare $\text{CV}_P = \sqrt{\operatorname{Var}(P)}/\mathbb{E}[P]$ against a Poisson distribution with the same mean.
3. Write a self-contained Python implementation of **Gillespie's Direct Stochastic Simulation Algorithm (SSA)** to simulate the exact CTMC and verify your analytical formulas numerically.

#### Solution to Exercise 2

1. **Exact Generator Derivation:** For any test function $f(m, p)$, the infinitesimal generator is:
   $$(\mathcal{A}f)(m, p) = k_m[f(m+1, p) - f] + \gamma_m m[f(m-1, p) - f] + k_p m[f(m, p+1) - f] + \gamma_p p[f(m, p-1) - f]$$
   Setting $\mathbb{E}[\mathcal{A}f] = 0$ at stationarity for each first- and second-order monomial yields the exact moments step by step. For $f = m$, $k_m - \gamma_m \mu_M = 0 \implies \mu_M = k_m / \gamma_m$. For $f = p$, $k_p \mu_M - \gamma_p \mu_P = 0 \implies \mu_P = (k_m k_p) / (\gamma_m \gamma_p)$. For $f = m^2$, $k_m(2\mu_M + 1) + \gamma_m(-2\mathbb{E}[M^2] + \mu_M) = 0$; substituting $k_m = \gamma_m \mu_M$ and $\mathbb{E}[M^2] = \operatorname{Var}(M) + \mu_M^2$ gives $\operatorname{Var}(M) = \mu_M$, so $F_M = 1$. For $f = mp$, $k_m \mu_P - \gamma_m \mathbb{E}[MP] + k_p \mathbb{E}[M^2] - \gamma_p \mathbb{E}[MP] = 0$; substituting $k_m \mu_P = \gamma_m \mu_M \mu_P$, $k_p \mu_M^2 = \gamma_p \mu_M \mu_P$, and $\mathbb{E}[M^2] = \mu_M^2 + \operatorname{Var}(M)$ gives:
   $$(\gamma_m + \gamma_p)\big(\mathbb{E}[MP] - \mu_M\mu_P\big) = k_p \operatorname{Var}(M) \implies \operatorname{Cov}(M, P) = \frac{k_p \mu_M}{\gamma_m + \gamma_p} = \frac{k_m k_p}{\gamma_m(\gamma_m + \gamma_p)}$$
   Finally, for $f = p^2$, $k_p(2\mathbb{E}[MP] + \mu_M) + \gamma_p(-2\mathbb{E}[P^2] + \mu_P) = 0$; using $k_p \mu_M = \gamma_p \mu_P$ and subtracting $2\gamma_p\mu_P^2 = 2k_p \mu_M \mu_P$ gives $2\gamma_p \operatorname{Var}(P) = 2k_p \operatorname{Cov}(M,P) + 2\gamma_p \mu_P$, and plugging in $\operatorname{Cov}(M,P) = \gamma_p \mu_P / (\gamma_m + \gamma_p)$ produces the translational-bursting Fano factor:
   $$F_P = \frac{\operatorname{Var}(P)}{\mu_P} = 1 + \frac{k_p}{\gamma_m + \gamma_p} = 1 + \frac{b}{1 + \gamma_p/\gamma_m}, \qquad b \triangleq \frac{k_p}{\gamma_m}$$

2. **Numerical Evaluation:** With $k_m = 2.0$, $\gamma_m = 0.2$, $k_p = 4.0$, and $\gamma_p = 0.02$ min⁻¹, we obtain $\mu_M = \operatorname{Var}(M) = 10.00$ ($F_M = 1.00$), burst size $b = 4.0 / 0.2 = 20.0$, $\mu_P = (2.0 \times 4.0)/(0.2 \times 0.02) = 2{,}000.00$, $\operatorname{Cov}(M, P) = (4.0 \times 10.0)/0.22 = 181.82$, and $F_P = 1 + 4.0/0.22 = 19.182$. Hence $\operatorname{Var}(P) = 38{,}363.64$ and $\text{CV}_P = \sqrt{38{,}363.64}/2000 = 0.0979$ (9.79%), compared to $\text{CV}_{\text{Poisson}} = 1/\sqrt{2000} = 0.0224$ (2.24%).

3. **Python Implementation (Gillespie Direct SSA):**

```python
import numpy as np

def gillespie_two_stage(km=2.0, gm=0.2, kp=4.0, gp=0.02, t_max=500.0, n_traj=2000, seed=42):
    """Exact Gillespie Direct SSA for two-stage gene expression."""
    rng = np.random.default_rng(seed)
    M_final = np.zeros(n_traj, dtype=int)
    P_final = np.zeros(n_traj, dtype=int)

    for k in range(n_traj):
        t, m, p = 0.0, 0, 0
        while t < t_max:
            a1, a2, a3, a4 = km, gm * m, kp * m, gp * p
            a0 = a1 + a2 + a3 + a4
            tau = -np.log(rng.random()) / a0
            if t + tau > t_max:
                break
            t += tau
            r = rng.random() * a0
            if r < a1:
                m += 1
            elif r < a1 + a2:
                m -= 1
            elif r < a1 + a2 + a3:
                p += 1
            else:
                p -= 1
        M_final[k], P_final[k] = m, p

    print(f"SSA (N={n_traj}): E[M]={M_final.mean():.2f}, Var(M)={M_final.var():.2f}")
    print(f"SSA (N={n_traj}): E[P]={P_final.mean():.2f}, Var(P)={P_final.var():.2f}, "
          f"F_P={P_final.var()/P_final.mean():.3f}")
    print("Exact Theory:     E[M]=10.00, Var(M)=10.00 | E[P]=2000.00, Var(P)=38363.64, F_P=19.182")

if __name__ == "__main__":
    gillespie_two_stage()
```

---

### Exercise 3: Moment-Closure Breakdown and Convex SDP Moment Bounds (Analytical + Python)

Consider the homodimerization network from Section 1.2: $\emptyset \xrightarrow{k_1} X$ and $2X \xrightarrow{k_2/2} \emptyset$, with $\alpha \triangleq k_1 / k_2$, propensities $\lambda_1(x) = k_1$ and $\lambda_2(x) = \frac{k_2}{2}x(x-1)$, and deterministic steady state $x_{\text{RRE}} = \sqrt{\alpha}$.

1. Derive the exact stationary moment equations for $f(x) = x$ and $f(x) = x^2$, and express $m_2$ and $m_3$ solely as affine functions of $m_1$.
2. Apply **Normal (Zero-Cumulant) Closure** ($m_3 = 3m_1 m_2 - 2m_1^3$) to obtain a cubic polynomial in $m_1$, and verify at $\alpha = 1.0$ that it breaks down completely (has no positive real root).
3. Using the Order-1.5 Hankel/Stieltjes SDP constraints $H_0^{(1)} = \begin{bmatrix} 1 & m_1 \\ m_1 & m_2 \end{bmatrix} \succeq 0$ and $H_1^{(1)} = \begin{bmatrix} m_1 & m_2 \\ m_2 & m_3 \end{bmatrix} \succeq 0$, derive exact closed-form analytical upper and lower bounds on $m_1$ for arbitrary $\alpha > 0$.
4. Formulate the general Order-$d$ SDP moment-bounding problem in Python using `cvxpy` for $\alpha = 4.0$ ($k_1 = 4$, $k_2 = 1$) to reproduce the Order-2.5 bounds $[2.0473, 2.2318]$ proving $\mathbb{E}[X] > x_{\text{RRE}} = 2.000$.

#### Solution to Exercise 3

1. **Affine Moment Hierarchy:** The generator is $(\mathcal{A}f)(x) = k_1[f(x+1) - f(x)] + \frac{k_2}{2}x(x-1)[f(x-2) - f(x)]$. For $f(x) = x$, setting $\mathbb{E}[\mathcal{A}x] = 0$ gives $k_1 - k_2(m_2 - m_1) = 0$, hence $m_2 = \alpha + m_1$. For $f(x) = x^2$, note that $(x+1)^2 - x^2 = 2x + 1$ and $(x-2)^2 - x^2 = -4(x-1)$, so $\frac{k_2}{2}x(x-1)[-4(x-1)] = -2k_2(x^3 - 2x^2 + x)$. Setting $\mathbb{E}[\mathcal{A}x^2] = 0$ yields $k_1(2m_1 + 1) - 2k_2(m_3 - 2m_2 + m_1) = 0$; dividing by $2k_2$ and substituting $m_2 = \alpha + m_1$ gives:
   $$m_3 = \alpha(m_1 + \tfrac{1}{2}) + 2(\alpha + m_1) - m_1 = (\alpha + 1)m_1 + 2.5\alpha$$

2. **Normal Closure Breakdown:** Equating $3m_1(\alpha + m_1) - 2m_1^3 = (\alpha + 1)m_1 + 2.5\alpha$ rearranges to:
   $$p(m_1) \triangleq 2m_1^3 - 3m_1^2 + (1 - 2\alpha)m_1 + 2.5\alpha = 0$$
   At $\alpha = 1.0$, $p(m_1) = 2m_1^3 - 3m_1^2 - m_1 + 2.5$. Its derivative $p'(m_1) = 6m_1^2 - 6m_1 - 1 = 0$ has its unique positive root (local minimum) at $m_1^* = \frac{3 + \sqrt{15}}{6} \approx 1.1455$, where $p(m_1^*) \approx 0.424 > 0$. Since $p(0) = 2.5 > 0$ and the minimum on $(0, \infty)$ is strictly positive, $p(m_1) = 0$ has **no positive real root**.

3. **Analytical Order-1.5 SDP Bounds:** By Sylvester's criterion (with $m_0 = 1 > 0$ and $m_1 > 0$), $H_0^{(1)} \succeq 0$ requires $m_2 - m_1^2 = \alpha + m_1 - m_1^2 \ge 0$, whose positive root gives the rigorous upper bound $m_1 \le \frac{1 + \sqrt{1 + 4\alpha}}{2}$. Likewise, $H_1^{(1)} \succeq 0$ requires $m_1 m_3 - m_2^2 \ge 0$; substituting $m_2 = \alpha + m_1$ and $m_3 = (\alpha + 1)m_1 + 2.5\alpha$ simplifies cleanly to:
   $$m_1\big((\alpha+1)m_1 + 2.5\alpha\big) - (\alpha + m_1)^2 = \alpha\big(m_1^2 + 0.5 m_1 - \alpha\big) \ge 0$$
   Since $\alpha > 0$, solving the quadratic gives the rigorous lower bound $m_1 \ge \frac{-0.5 + \sqrt{0.25 + 4\alpha}}{2}$. At $\alpha = 4.0$, these closed-form bounds yield $m_1 \in [1.7656, 2.5615]$, cleanly bracketing the exact CME mean 2.1385.

4. **Python Convex SDP Solver (`cvxpy`) for Arbitrary Relaxation Order:**

```python
import cvxpy as cp
import numpy as np
from math import comb

def sdp_dimerization_bounds(k1=4.0, k2=1.0, order_h0=3, order_h1=3):
    """
    Rigorous lower and upper bounds on steady-state E[X] for 0->X (k1), 2X->0 (k2/2)
    via Stieltjes/Hankel semidefinite programming (Ghusinga et al. 2017).
    order_h0=3, order_h1=3 corresponds to Order 2.5 (moments m0..m5).
    """
    D = max(2 * order_h0 - 2, 2 * order_h1 - 1)
    m = cp.Variable(D + 1)
    constraints = [m[0] == 1.0]

    # Exact stationary moment equations: E[A(x^n)] = 0 for n = 1 .. D-1
    for n in range(1, D):
        lhs = 0
        for j in range(n):
            lhs += k1 * comb(n, j) * m[j]
        for j in range(n):
            coef = 0.5 * k2 * comb(n, j) * ((-2) ** (n - j))
            lhs += coef * (m[j + 2] - m[j + 1])
        constraints.append(lhs == 0)

    H0 = cp.bmat([[m[i + j] for j in range(order_h0)] for i in range(order_h0)])
    H1 = cp.bmat([[m[i + j + 1] for j in range(order_h1)] for i in range(order_h1)])
    constraints += [H0 >> 0, H1 >> 0]

    lb = cp.Problem(cp.Minimize(m[1]), constraints).solve(solver=cp.SCS, eps=1e-9)
    ub = cp.Problem(cp.Maximize(m[1]), constraints).solve(solver=cp.SCS, eps=1e-9)
    print(f"SDP Bounds (H0:{order_h0}x{order_h0}, H1:{order_h1}x{order_h1}): "
          f"E[X] in [{lb:.4f}, {ub:.4f}]  (RRE = {np.sqrt(k1/k2):.4f}, Exact = 2.1385)")

if __name__ == "__main__":
    sdp_dimerization_bounds(4.0, 1.0, order_h0=3, order_h1=3)  # Prints [2.0473, 2.2318]
```

---

### Exercise 4: FSP Error Certificate and the Quartic-Root Signaling Budget (Analytical + Python)

1. **FSP Certificate Proof:** Partition the infinite CME matrix $A$ into a finite subset $J$ and its complement $J'$:
   $$\begin{bmatrix} \dot{P}_J \\ \dot{P}_{J'} \end{bmatrix} = \begin{bmatrix} A_J & A_{JJ'} \\ A_{J'J} & A_{J'} \end{bmatrix} \begin{bmatrix} P_J \\ P_{J'} \end{bmatrix}$$
   Assuming initial support lies inside $J$ ($P_{J'}(0) = 0$) and using the facts that $A_J$ is Metzler (so $\exp(A_J t) \ge 0$ elementwise) and $A_{JJ'} \ge 0$, prove the Munsky–Khammash bound $P_J^{\text{FSP}}(t_f) \le P_J(t_f)$ and deduce $\|P(t_f) - P^{\text{FSP}}(t_f)\|_1 = 1 - \mathbf{1}^\top P_J^{\text{FSP}}(t_f)$.
2. **Python FSP Verification:** Write a Python script solving the birth-death CME ($\emptyset \xrightarrow{k=5} X$, $X \xrightarrow{\gamma=1} \emptyset$, $X(0) = 0$, $t_f = 5$) via `scipy.linalg.expm` for $J \in \{8, 12, 16, 20\}$ and verify the exact error certificate against the analytical Poisson distribution with mean $\lambda(t_f) = \frac{k}{\gamma}(1 - e^{-\gamma t_f})$.
3. **Quartic-Root Metabolic Budget:** Using Theorem 2 (Lestas–Vinnicombe–Paulsson), calculate the minimum signaling-to-plant ratio $N_2 / N_1$ required to reduce standard deviation relative to a Poisson baseline by factors of 2x, 5x, and 10x. If the signaling species $X_2$ is produced in translational bursts of size $b_2 = 10$ across a 2-step cascade ($n = 2$), by what factor does the total molecular budget multiply?

#### Solution to Exercise 4

1. **Proof of the FSP Certificate:** Solving the upper block ODE via variation of constants gives:
   $$P_J(t_f) = \exp(A_J t_f) P_J(0) + \int_0^{t_f} \exp\big(A_J(t_f - \tau)\big)\,A_{JJ'}\,P_{J'}(\tau)\,d\tau$$
   Because $A_J$ is Metzler, $\exp(A_J t) \ge 0$ elementwise for all $t \ge 0$; likewise $A_{JJ'} \ge 0$ (off-diagonal entries of $A$) and $P_{J'}(\tau) \ge 0$ (probabilities). Thus the integral is elementwise nonnegative, proving $P_J^{\text{FSP}}(t_f) \triangleq \exp(A_J t_f) P_J(0) \le P_J(t_f)$. Embedding $P^{\text{FSP}}(t_f) = (P_J^{\text{FSP}}(t_f), 0)^\top$ on the full state space, every component of $P(t_f) - P^{\text{FSP}}(t_f)$ is nonnegative, so its $L_1$ norm collapses to a simple sum:
   $$\big\|P(t_f) - P^{\text{FSP}}(t_f)\big\|_1 = \mathbf{1}^\top P(t_f) - \mathbf{1}^\top P_J^{\text{FSP}}(t_f) = 1 - \mathbf{1}^\top P_J^{\text{FSP}}(t_f)$$
   Whenever $1 - \mathbf{1}^\top P_J^{\text{FSP}}(t_f) \le \epsilon$, the total $L_1$ error is rigorously certified to be at most $\epsilon$. $\blacksquare$

2. **Python FSP Verification Script:**

```python
import numpy as np
from scipy.linalg import expm
from scipy.stats import poisson

def fsp_birth_death_demo(k=5.0, gamma=1.0, tf=5.0, cutoffs=(8, 12, 16, 20)):
    lam_tf = (k / gamma) * (1.0 - np.exp(-gamma * tf))
    for J in cutoffs:
        AJ = np.zeros((J + 1, J + 1))
        for x in range(J + 1):
            AJ[x, x] -= (k + gamma * x)  # Includes birth outflow to sink at x = J
            if x < J:
                AJ[x + 1, x] += k
            if x > 0:
                AJ[x - 1, x] += gamma * x
        p0 = np.zeros(J + 1); p0[0] = 1.0
        p_fsp = expm(AJ * tf) @ p0
        cert_eps = 1.0 - np.sum(p_fsp)
        p_exact = poisson.pmf(np.arange(J + 1), lam_tf)
        true_l1 = np.sum(np.abs(p_exact - p_fsp)) + (1.0 - np.sum(p_exact))
        print(f"J={J:2d} | 1^T P_FSP={np.sum(p_fsp):.6f} | Cert eps={cert_eps:.3e} | True L1={true_l1:.3e}")

if __name__ == "__main__":
    fsp_birth_death_demo()
    # Verified output: J=8 -> 4.193e-1, J=12 -> 2.506e-2, J=16 -> 3.519e-4, J=20 -> 1.783e-6
```

3. **Quartic-Root Budget Calculation:** From Theorem 2, inverting $s \triangleq \sigma_1 / \sigma_{\text{Poisson}} = \sqrt{\frac{2}{1 + \sqrt{1 + 4r}}}$ for $r = N_2 / N_1$ yields $r = s^{-4} - s^{-2}$. For a 2x noise reduction ($s = 1/2$), we need $N_2 / N_1 \ge 2^4 - 2^2 = 12$; for a 5x reduction ($s = 1/5$), $N_2 / N_1 \ge 5^4 - 5^2 = 600$; and for a 10x reduction ($s = 1/10$), $N_2 / N_1 \ge 10^4 - 10^2 = 9{,}900$. Now account for translational bursting ($b_2 = 10$) and a 2-step cascade ($n = 2$): each burst of 10 signaling molecules counts as only one independent Shannon event (multiplying molecule counts by $b_2 = 10$), and a 2-step cascade obeys $N_{\text{tot}} \ge n^2 N_{\text{eff}}$ (multiplying by $n^2 = 4$). Together, the signaling budget inflates by $b_2 \cdot n^2 = 40\times$, meaning a 10x noise reduction across a bursty 2-step biological cascade would demand at least **396,000 signaling molecules** per controlled molecule per lifetime. No wonder evolution rarely tries to defeat intrinsic noise by brute force—and why, in Chapters 2 and 3, we turn to how living cells achieve rock-solid **mean** regulation (*Robust Perfect Adaptation*) directly inside the stochastic, positive-orthant world.

---

## Key References

* Anderson, D. F., & Kurtz, T. G. (2015). *Stochastic Analysis of Biochemical Systems*. Springer.
* Briat, C., Gupta, A., & Khammash, M. (2016). Antithetic integral feedback ensures robust perfect adaptation in noisy biomolecular networks. *Cell Systems*, 2(1), 15–26.
* Briat, C., & Khammash, M. (2023). Noise in biomolecular systems: Modeling, analysis, and control implications. *Annual Review of Control, Robotics, and Autonomous Systems*, 6, 283–311.
* Del Vecchio, D., Ninfa, A. J., & Sontag, E. D. (2008). Modular cell biology: Retroactivity and insulation. *Molecular Systems Biology*, 4, 161.
* Filo, M., Gupta, A., & Khammash, M. (2024). Anti-windup strategies for biomolecular control systems facilitated by model reduction theory for sequestration networks. *Science Advances*, 10.
* Ghusinga, K. R., Vargas-Garcia, C. A., Lamperski, A., & Singh, A. (2017). Exact lower and upper bounds on stationary moments in stochastic biochemical systems. *Physical Biology*, 14(4), 04LT01.
* Gillespie, D. T. (2000). The chemical Langevin equation. *Journal of Chemical Physics*, 113(1), 297–306.
* Kuntz, J., Thomas, P., Stan, G.-B., & Barahona, M. (2017). Bounding the stationary distributions of the chemical master equation via mathematical programming. *Journal of Chemical Physics*, 146, 074105.
* Lestas, I., Vinnicombe, G., & Paulsson, J. (2010). Fundamental limits on the suppression of molecular fluctuations. *Nature*, 467, 174–178.
* Munsky, B., & Khammash, M. (2006). The finite state projection algorithm for the solution of the chemical master equation. *Journal of Chemical Physics*, 124(4), 044104.
* Oishi, K., & Klavins, E. (2011). Biomolecular implementation of linear I/O systems. *IET Systems Biology*, 5(4), 252–260.
* Qian, Y., Huang, H.-H., Jiménez, J. I., & Del Vecchio, D. (2017). Resource competition shapes the response of genetic circuits. *ACS Synthetic Biology*, 6(7), 1263–1272.
* Schnoerr, D., Sanguinetti, G., & Grima, R. (2014). Validity conditions for moment closure approximations in stochastic chemical kinetics. *Journal of Chemical Physics*, 141, 084103.
* Schnoerr, D., Sanguinetti, G., & Grima, R. (2015). Comparison of different moment-closure approximations for stochastic chemical kinetics. *Journal of Chemical Physics*, 143, 185101.
* Schnoerr, D., Sanguinetti, G., & Grima, R. (2017). Approximation and inference methods for stochastic biochemical kinetics—a tutorial review. *Journal of Physics A: Mathematical and Theoretical*, 50(9), 093001.
* Singh, A., & Hespanha, J. P. (2007). A derivative matching approach to moment closure for the stochastic logistic model. *Bulletin of Mathematical Biology*, 69, 1909–1925.
