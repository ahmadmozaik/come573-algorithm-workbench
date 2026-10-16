# Initial architecture

The application is divided into four layers:

1. **Algorithms** implement a consistent interface and return operation metrics.
2. **Benchmarking** creates controlled datasets, executes repeated trials, verifies outputs, and records measurements.
3. **Recommendation** evaluates dataset properties, theoretical constraints, and observed results to suggest suitable algorithms.
4. **GUI** gathers user input and presents tables, charts, execution details, and exports.

Algorithm implementations must not depend on GUI classes. The benchmarking layer may call algorithms, and the GUI may call benchmarking and recommendation services. This direction keeps the algorithms testable and prevents circular dependencies.

The exact behavior of Aburas's three-sets search remains pending until the official lecture pseudocode or specification is added.
