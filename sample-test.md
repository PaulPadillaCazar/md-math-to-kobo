# Mathematical Physics Notes for Kobo Libra

This sample document verifies that Pandoc and Typst render crisp monochrome typography, inline and display mathematics, wrapped code blocks, and compact tables tailored for the 7-inch Kobo Libra B&W display ($107.0\,\text{mm} \times 142.2\,\text{mm}$).

## 1. Inline Math and Greek Symbols

Einstein's mass–energy equivalence $E = mc^2$ generalizes for a particle of momentum $p$ to $E^2 = (pc)^2 + (mc^2)^2$. In quantum mechanics and continuum physics, Greek symbols such as $\alpha, \beta, \gamma, \delta, \varepsilon, \theta, \lambda, \mu, \nu, \pi, \rho, \sigma, \phi, \psi, \omega$ and uppercase $\Gamma, \Delta, \Theta, \Lambda, \Sigma, \Phi, \Psi, \Omega$ appear frequently alongside inline operators like $\nabla \cdot \mathbf{E} = \rho / \varepsilon_0$.

## 2. Aligned Multi-Line Equations

Consider a damped harmonic oscillator with natural frequency $\omega_0$ and damping ratio $\zeta$:

$$
\begin{aligned}
\ddot{x}(t) + 2\zeta\omega_0 \dot{x}(t) + \omega_0^2 x(t) &= 0, \\
r^2 + 2\zeta\omega_0 r + \omega_0^2 &= 0, \\
r_{\pm} &= -\zeta\omega_0 \pm \omega_0\sqrt{\zeta^2 - 1}.
\end{aligned}
$$

## 3. Integrals and Special Functions

The Gaussian integral and the Euler Gamma function demonstrate clean limits, radicals, and fractions:

$$
\int_{-\infty}^{\infty} e^{-\alpha x^2}\,dx = \sqrt{\frac{\pi}{\alpha}}, \qquad \alpha > 0
$$

$$
\Gamma(z) = \int_0^{\infty} t^{z - 1} e^{-t}\,dt, \qquad \operatorname{Re}(z) > 0
$$

## 4. Matrices and Linear Algebra

A $3 \times 3$ rotation matrix about the $z$-axis by angle $\theta$ and its eigenvalue equation:

$$
R_z(\theta) = \begin{pmatrix}
\cos\theta & -\sin\theta & 0 \\
\sin\theta & \cos\theta & 0 \\
0 & 0 & 1
\end{pmatrix}, \qquad
\det(R_z(\theta) - \lambda I) = 0
$$

## 5. Table Wrapping Check

| Quantity | Symbol | Typical Expression | Physical Meaning |
| :--- | :--- | :--- | :--- |
| Action | $S$ | $\int L(q, \dot{q}, t)\,dt$ | Stationary along classical trajectories |
| Partition function | $Z$ | $\sum_i e^{-\beta E_i}$ | Encodes equilibrium statistical mechanics |
| Entropy | $S_{\text{B}}$ | $-k_{\text{B}} \sum_i p_i \ln p_i$ | Measures microscopic state uncertainty |

## 6. Code Block Wrapping Check

```python
def compute_spectral_density(frequencies, damping_ratio=0.15, natural_frequency=1.0):
    """Evaluate a normalized Lorentzian response with a deliberately long line to verify wrapping."""
    reference_url = "https://example.org/kobo-libra/monochrome-typography/verylongunbrokenpathsegment/response_curve"
    return [1.0 / ((natural_frequency**2 - w**2)**2 + (2 * damping_ratio * natural_frequency * w)**2)**0.5 for w in frequencies]
```
